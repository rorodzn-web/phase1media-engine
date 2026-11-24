"""Frame pipeline: decode each clip (with colour-correct YUV->RGB and optional input LUT), apply the virtual
camera per frame with sub-pixel affine warps, then encode with burned-in libass captions and the mixed audio."""
from __future__ import annotations

import queue
import subprocess
import threading
from pathlib import Path

import cv2
import numpy as np

from ..captions.fonts import libass_dir
from ..env.gpu import libplacebo_available
from ..timeline.schema import Timeline
from ..util import BT709_FRAME_TAGS, P1MError, ffmpeg_filter_path as _filter_path, require_tool
from .camera import affine_for, camera_at, max_zoom_in_range

_MATRIX = {"bt709": "bt709", "bt470bg": "bt601", "smpte170m": "bt601", "bt2020nc": "bt2020", "bt2020c": "bt2020"}


def _hex_bgr(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16)


def hdr_to_sdr_chain(probe_video: dict, engine: str) -> list[str]:
    """HLG/PQ BT.2020 -> SDR BT.709 (limited range YUV, 10-bit). The source's colour tags are restated from the
    ORIGINAL's probe (`setparams`/explicit zscale inputs) so 8-bit proxies, which may lose their tags, convert
    identically. engine 'libplacebo': BT.2390 tonemap on the GPU via Vulkan (best: keeps warm whites and skin natural
    on iPhone HLG); 'zscale': CPU fallback (mobius)."""
    trc = probe_video.get("color_transfer") or "arib-std-b67"
    prim = probe_video.get("color_primaries") or "bt2020"
    cs = probe_video.get("color_space") or "bt2020nc"
    rng = "pc" if probe_video.get("color_range") == "pc" else "tv"
    if engine == "libplacebo":
        return [f"setparams=color_primaries={prim}:color_trc={trc}:colorspace={cs}:range={rng}",
                "libplacebo=tonemapping=bt.2390:colorspace=bt709:color_primaries=bt709:color_trc=bt709"
                ":range=tv:format=yuv420p10le"]
    return [f"zscale=tin={trc}:min={cs}:pin={prim}:rin={rng}:t=linear:npl=100", "format=gbrpf32le",
            "zscale=p=bt709", "tonemap=tonemap=mobius:desat=0", "zscale=t=bt709:m=bt709:r=tv", "format=yuv420p10le"]


def decode_filter(width: int, height: int, fps: float, probe_video: dict | None, lut: str | None,
                  crop: tuple[int, int, int, int] | None = None, look_lut: str | None = None,
                  hdr: str | None = None) -> str:
    """crop = (x, y, w, h) in the scaled (width x height) pixel space: only the part of the frame the virtual
    camera can ever see is converted, LUT-processed and piped to Python (a 9:16 cut from 16:9 uses ~1/3).
    hdr = None | 'libplacebo' | 'zscale': HDR->SDR conversion engine (see hdr_to_sdr_chain)."""
    pv = probe_video or {}
    chain = [f"fps={fps}"]
    if hdr:
        chain += hdr_to_sdr_chain(pv, hdr)
        matrix, rng = "bt709", "tv"
    else:
        matrix = _MATRIX.get(pv.get("color_space") or "", "bt709" if (pv.get("height") or 1080) >= 720 else "bt601")
        rng = "pc" if pv.get("color_range") == "pc" else "tv"
    chain.append(f"scale={width}:{height}:flags=bicubic:in_color_matrix={matrix}:in_range={rng}")
    if crop and (crop[2], crop[3]) != (width, height):
        chain.append(f"crop={crop[2]}:{crop[3]}:{crop[0]}:{crop[1]}:exact=1")
    for f in (lut, look_lut):
        if f:
            chain += ["format=rgb48le", f"lut3d=file={_filter_path(f)}:interp=tetrahedral"]
    chain.append("format=bgr24")
    return ",".join(chain)


CROP_PAD = 4  # px of real image kept beyond the visible window: covers the bicubic kernel (2 px) + rounding


def visible_window(mats: list[np.ndarray], out_w: int, out_h: int, src_w: int, src_h: int) -> tuple[int, int, int, int]:
    """Union over frames of the source rectangle that lands inside the output (camera = scale + translate),
    padded and aligned to even pixels. Returns (x, y, w, h) clamped to the source."""
    x0 = y0 = float("inf")
    x1 = y1 = float("-inf")
    for M in mats:
        k_x, k_y, tx, ty = M[0, 0], M[1, 1], M[0, 2], M[1, 2]
        x0, x1 = min(x0, -tx / k_x), max(x1, (out_w - tx) / k_x)
        y0, y1 = min(y0, -ty / k_y), max(y1, (out_h - ty) / k_y)
    xa = max(0, int(np.floor(x0)) - CROP_PAD) // 2 * 2
    ya = max(0, int(np.floor(y0)) - CROP_PAD) // 2 * 2
    xb = min(src_w, int(np.ceil(x1)) + CROP_PAD)
    yb = min(src_h, int(np.ceil(y1)) + CROP_PAD)
    w, h = max(2, (xb - xa + 1) // 2 * 2), max(2, (yb - ya + 1) // 2 * 2)
    w, h = min(w, src_w - xa), min(h, src_h - ya)
    return xa, ya, w, h


class _FramePipe:
    """Reads fixed-size raw frames from an FFmpeg pipe on a background thread (readinto preallocated
    buffers; no per-chunk copies), so decoding overlaps the warp + encode in the main thread."""

    def __init__(self, proc: subprocess.Popen, frame_bytes: int, n: int, depth: int = 6):
        self.proc, self.size, self.n = proc, frame_bytes, n
        self.q: queue.Queue = queue.Queue(maxsize=depth)
        self.t = threading.Thread(target=self._run, daemon=True)
        self.t.start()

    def _run(self):
        try:
            for _ in range(self.n):
                buf = bytearray(self.size)
                view, got = memoryview(buf), 0
                while got < self.size:
                    r = self.proc.stdout.readinto(view[got:])
                    if not r:
                        break
                    got += r
                if got < self.size:
                    break
                self.q.put(buf)
        except (OSError, ValueError):
            pass
        finally:
            self.q.put(None)

    def __iter__(self):
        while True:
            b = self.q.get()
            if b is None:
                return
            yield b

    def close(self):
        """Call after killing the process: unblock the reader if the consumer stopped early, then join."""
        while self.t.is_alive():
            try:
                self.q.get(timeout=0.05)
            except queue.Empty:
                pass
        self.proc.stdout.close()


class FrameRenderer:
    def __init__(self, tl: Timeline, resolve, source_info: dict[str, dict], out_w: int, out_h: int,
                 use_proxies: bool, quality: str = "final", crop: bool = True):
        self.crop = crop  # decode only the visible window (identical output; False = legacy full-frame path)
        self.tl, self.resolve, self.info = tl, resolve, source_info
        self.w, self.h, self.use_proxies = out_w, out_h, use_proxies
        self.interp = cv2.INTER_CUBIC if quality == "final" else cv2.INTER_LINEAR
        self.bg = _hex_bgr(tl.output.background)

    def clip_frames(self, with_info: bool = False):
        """Yield (global_frame_index, BGR frame) for the whole timeline; with_info=True yields a third item:
        {clip, source, src_t, M (2x3, decoded-frame px -> output px), dw, dh} - the exact transform used for this
        frame, so masks and tracked graphics can be mapped into the same output space."""
        tl, fps = self.tl, self.tl.output.fps
        t = 0.0
        for clip in tl.clips:
            f0, f1 = round(t * fps), round((t + clip.duration) * fps)
            n = f1 - f0
            t0 = t
            t += clip.duration
            if n <= 0:
                continue
            src = tl.sources[clip.source]
            path = self.resolve(src, self.use_proxies)
            pv = (self.info.get(clip.source) or {}).get("video") or {}
            sw, sh = pv.get("width"), pv.get("height")
            if not sw:
                raise P1MError(f"Source {clip.source} has no video stream")
            # decode only the pixels we need: enough for the max zoom of this clip at output resolution
            b = max(self.w / sw, self.h / sh) if clip.reframe.mode == "cover" else min(self.w / sw, self.h / sh)
            zmax = max_zoom_in_range(tl, t0, t0 + clip.duration, fps)
            f = min(1.0, b * zmax * 1.02)
            dw, dh = max(2, int(round(sw * f / 2)) * 2), max(2, int(round(sh * f / 2)) * 2)
            lut = None
            if tl.color.apply_input_transforms and src.input_lut:
                lut = src.input_lut
            mats = []
            for j in range(n):
                zoom, anchor = camera_at(tl, (f0 + j) / fps)
                mats.append(affine_for(dw, dh, self.w, self.h, clip.reframe.focus, zoom, anchor, clip.reframe.mode))
            cx, cy, cw, ch = visible_window(mats, self.w, self.h, dw, dh) if self.crop else (0, 0, dw, dh)
            hdr = None
            if tl.color.apply_input_transforms and src.input_transform == "hdr_to_sdr" and not lut:
                hdr = "libplacebo" if libplacebo_available() else "zscale"
            # proxies are scaled YUV->YUV, so they keep the original matrix/range: same decode settings
            vf = decode_filter(dw, dh, fps, pv, lut, (cx, cy, cw, ch), tl.color.lut, hdr)
            cmd = [require_tool("ffmpeg"), "-hide_banner", "-nostdin", "-loglevel", "error",
                   *(["-init_hw_device", "vulkan"] if hdr == "libplacebo" else []),
                   "-ss", f"{clip.src_in:.6f}", "-i", str(path), "-t", f"{n / fps + 0.5:.6f}",
                   "-an", "-vf", vf, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
            reader = _FramePipe(proc, cw * ch * 3, n)
            frames = iter(reader)
            shift = np.array([cx, cy], dtype=np.float64)
            last = None
            try:
                for j in range(n):
                    buf = next(frames, None)
                    if buf is not None:
                        last = np.frombuffer(buf, dtype=np.uint8).reshape(ch, cw, 3)
                    elif last is None:
                        err = proc.stderr.read().decode(errors="replace")[-400:]
                        raise P1MError(f"Could not decode {path} at {clip.src_in:.2f}s: {err}")
                    M = mats[j].copy()
                    M[:, 2] += M[:, :2] @ shift  # crop offset: window pixel (u, v) = decoded (u + cx, v + cy)
                    out = cv2.warpAffine(last, M, (self.w, self.h), flags=self.interp,
                                         borderMode=cv2.BORDER_CONSTANT, borderValue=self.bg)
                    if with_info:
                        yield f0 + j, out, {"clip": clip.id, "source": clip.source, "src_t": clip.src_in + j / fps,
                                            "M": mats[j], "dw": dw, "dh": dh}
                    else:
                        yield f0 + j, out
            finally:
                proc.kill()
                proc.wait()
                reader.close()


def encode(frames, total_frames: int, out_w: int, out_h: int, fps: float, audio_wav: Path | None,
           ass_path: Path | None, out_path: Path, crf: int, preset: str, audio_bitrate: str,
           codec: str = "h264") -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    vf = []
    if ass_path:
        vf.append(f"ass={_filter_path(ass_path)}:fontsdir={_filter_path(libass_dir())}")
    cmd = [require_tool("ffmpeg"), "-hide_banner", "-nostdin", "-loglevel", "error", "-y",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{out_w}x{out_h}", "-r", str(fps), "-i", "-"]
    if audio_wav:
        cmd += ["-i", str(audio_wav)]
    if codec == "prores":
        vf.append(f"scale=out_color_matrix=bt709:out_range=tv,format=yuv422p10le,{BT709_FRAME_TAGS}")
        cmd += ["-vf", ",".join(vf), "-c:v", "prores_ks", "-profile:v", "3"]
        acodec = ["-c:a", "pcm_s24le"]
    else:
        vf.append(f"scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,{BT709_FRAME_TAGS}")
        cmd += ["-vf", ",".join(vf), "-c:v", "libx264", "-crf", str(crf), "-preset", preset,
                "-profile:v", "high", "-movflags", "+faststart"]
        acodec = ["-c:a", "aac", "-b:a", audio_bitrate]
    cmd += ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
    if audio_wav:
        cmd += ["-map", "0:v:0", "-map", "1:a:0"] + acodec
    cmd += ["-frames:v", str(total_frames), str(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    written = 0
    try:
        for _, fr in frames:
            proc.stdin.write(memoryview(np.ascontiguousarray(fr)).cast("B"))  # no tobytes() copy
            written += 1
    except BrokenPipeError:
        pass
    finally:
        try:
            proc.stdin.close()
        except BrokenPipeError:
            pass
    err = proc.stderr.read().decode(errors="replace")
    if proc.wait() != 0:
        raise P1MError(f"Encoder failed: {err[-1500:]}")
    if written != total_frames:
        raise P1MError(f"Frame count mismatch: wrote {written}, expected {total_frames}")
    return out_path
