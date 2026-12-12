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
from .camera import affine_for, camera_at, lock_zoom_needed, max_zoom_in_range, move_at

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
        from ..env.gpu import vulkan_is_software
        # software Vulkan (lavapipe): contrast recovery draws a grid of lines over the picture -> off there only;
        # it is a subtle detail pass, the tone mapping (and so the colour) is the same as on the PC's GPU
        cr = ":contrast_recovery=0" if vulkan_is_software() else ""
        return [f"setparams=color_primaries={prim}:color_trc={trc}:colorspace={cs}:range={rng}",
                "libplacebo=tonemapping=bt.2390:colorspace=bt709:color_primaries=bt709:color_trc=bt709"
                f":range=tv:format=yuv420p10le{cr}"]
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
    """Union over frames of the source rectangle that lands inside the output (camera = scale + translate, or
    rotation too under a face lock with roll),
    padded and aligned to even pixels. Returns (x, y, w, h) clamped to the source."""
    x0 = y0 = float("inf")
    x1 = y1 = float("-inf")
    for M in mats:
        if M[0, 1] == 0 and M[1, 0] == 0:
            k_x, k_y, tx, ty = M[0, 0], M[1, 1], M[0, 2], M[1, 2]
            x0, x1 = min(x0, -tx / k_x), max(x1, (out_w - tx) / k_x)
            y0, y1 = min(y0, -ty / k_y), max(y1, (out_h - ty) / k_y)
        else:  # rotated (face lock with roll): bounding box of the four output corners in source space
            Mi = cv2.invertAffineTransform(M)
            c = Mi @ np.array([[0, out_w, 0, out_w], [0, 0, out_h, out_h], [1, 1, 1, 1]], dtype=np.float64)
            x0, x1 = min(x0, c[0].min()), max(x1, c[0].max())
            y0, y1 = min(y0, c[1].min()), max(y1, c[1].max())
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
                 use_proxies: bool, quality: str = "final", crop: bool = True, locks: dict | None = None):
        self.locks = locks or {}  # source id -> face-lock path (analysis/facelock.py), for camera moves with `lock`
        self._smoothed: dict = {}
        self.lock_report: dict[str, dict] = {}  # move id -> {"zoom_floor", "clamped_frames"}
        self.crop = crop  # decode only the visible window (identical output; False = legacy full-frame path)
        self.tl, self.resolve, self.info = tl, resolve, source_info
        self.w, self.h, self.use_proxies = out_w, out_h, use_proxies
        self.interp = cv2.INTER_CUBIC if quality == "final" else cv2.INTER_LINEAR
        self.bg = _hex_bgr(tl.output.background)

    def _src_time(self, clip, tau: float) -> float:
        """Source time for output offset tau; outside [0, duration] (transition handles) it continues at the
        edge speed (the caller clamps it to the source)."""
        if tau < 0:
            return clip.src_in + tau * (clip.speed_ramp[0].speed if clip.speed_ramp else clip.speed)
        if tau > clip.duration:
            return clip.src_out + (tau - clip.duration) * (clip.speed_ramp[-1].speed if clip.speed_ramp else clip.speed)
        return clip.src_at(tau)

    def _locks(self, clip, gs, times, sw, sh, last_frame):
        """Per frame: None or (move id, locked source point, output point, roll) for camera moves with a face lock,
        and {move id: base zoom} (auto_zoom: the constant zoom at which this clip's lock never clamps; the move's
        own scales multiply it, so a punch-in stays a punch-in)."""
        tl, fps = self.tl, self.tl.output.fps
        out: list = [None] * len(gs)
        if not any(m.lock for m in tl.camera):
            return out, {}
        from ..analysis.facelock import lock_at, smoothed
        path = self.locks.get(clip.source)
        groups: dict[str, list[int]] = {}
        for j, g in enumerate(gs):
            m = move_at(tl, min(max(g, 0), last_frame) / fps)
            if m is None or m.lock is None:
                continue
            if path is None:
                raise P1MError(f"camera move {m.id} has a face lock but there is no face-lock path for source "
                               f"{clip.source} (run `p1m facelock`)")
            key = (clip.source, m.lock.smoothing)
            if key not in self._smoothed:
                self._smoothed[key] = smoothed(path, m.lock.smoothing)
            p = lock_at(self._smoothed[key], times[j])
            if p is None:
                continue
            out[j] = (m.id, (p[0], p[1]), tuple(m.lock.at), p[2] if m.lock.rotate else 0.0)
            groups.setdefault(m.id, []).append(j)
        floors: dict[str, float] = {}
        for mid, js in groups.items():
            lock = next(m.lock for m in tl.camera if m.id == mid)
            if lock.strength < 1.0:  # follow only part of the motion, around the mean position in this clip
                mx = float(np.mean([out[j][1][0] for j in js]))
                my = float(np.mean([out[j][1][1] for j in js]))
                for j in js:
                    a, (x, y), at, r = out[j]
                    out[j] = (a, (mx + lock.strength * (x - mx), my + lock.strength * (y - my)), at,
                              r * lock.strength)
            need = lock_zoom_needed(sw, sh, self.w, self.h, [out[j][1] for j in js], lock.at,
                                    [out[j][3] for j in js], clip.reframe.mode)
            if lock.auto_zoom:
                floors[mid] = min(4.0, max(1.0, need * 1.003))
            rep = self.lock_report.setdefault(mid, {"zoom_needed": 0.0, "auto_zoom": lock.auto_zoom})
            rep["zoom_needed"] = round(max(rep["zoom_needed"], need), 4)
        return out, floors

    def _clip_stream(self, clip, f0: int, n: int, pre: int, post: int, t0: float):
        """Yield (global_frame, BGR frame, info) for global frames [f0 - pre, f0 + n + post): the clip's own frames
        plus transition handles. Retimed clips (speed / speed_ramp) decode at the source rate and pick (slow motion:
        blend) the source frames each output frame needs."""
        tl, fps = self.tl, self.tl.output.fps
        src = tl.sources[clip.source]
        path = self.resolve(src, self.use_proxies)
        pv = (self.info.get(clip.source) or {}).get("video") or {}
        sw, sh = pv.get("width"), pv.get("height")
        if not sw:
            raise P1MError(f"Source {clip.source} has no video stream")
        src_dur = (self.info.get(clip.source) or {}).get("duration") or float("inf")
        gs = list(range(f0 - pre, f0 + n + post))
        times = [min(max(self._src_time(clip, (g - f0) / fps), 0.0), max(0.0, src_dur - 1.0 / fps)) for g in gs]
        b = max(self.w / sw, self.h / sh) if clip.reframe.mode == "cover" else min(self.w / sw, self.h / sh)
        zmax = max_zoom_in_range(tl, max(0.0, t0 - pre / fps), t0 + clip.duration + post / fps, fps)
        last_frame = max(0, round(tl.duration * fps) - 1)
        locks, floors = self._locks(clip, gs, times, sw, sh, last_frame)
        if floors:
            zmax = zmax * max(floors.values())
        f = min(1.0, b * zmax * 1.02)
        dw, dh = max(2, int(round(sw * f / 2)) * 2), max(2, int(round(sh * f / 2)) * 2)
        lut = src.input_lut if (tl.color.apply_input_transforms and src.input_lut) else None
        mats = []
        for j, g in enumerate(gs):
            zoom, anchor = camera_at(tl, min(max(g, 0), last_frame) / fps)
            lk = locks[j]
            if lk is None:
                mats.append(affine_for(dw, dh, self.w, self.h, clip.reframe.focus, zoom, anchor, clip.reframe.mode))
            else:
                mid, pt, at, roll = lk
                mats.append(affine_for(dw, dh, self.w, self.h, clip.reframe.focus, zoom * floors.get(mid, 1.0),
                                       anchor, clip.reframe.mode, lock=(pt, at), roll=roll))
        cx, cy, cw, ch = visible_window(mats, self.w, self.h, dw, dh) if self.crop else (0, 0, dw, dh)
        hdr = None
        if tl.color.apply_input_transforms and src.input_transform == "hdr_to_sdr" and not lut:
            hdr = "libplacebo" if libplacebo_available() else "zscale"
        retimed = clip.retimed
        lo = min(times)
        # retimed: decode at the source rate and index by source time; normal: 1:1 at the output rate (as before)
        dec_fps = (pv.get("fps") or fps) if retimed else fps
        span = (max(times) - lo) if retimed else len(gs) / fps
        vf = decode_filter(dw, dh, dec_fps, pv, lut, (cx, cy, cw, ch), tl.color.lut, hdr)
        cmd = [require_tool("ffmpeg"), "-hide_banner", "-nostdin", "-loglevel", "error",
               *(["-init_hw_device", "vulkan"] if hdr == "libplacebo" else []),
               "-ss", f"{lo:.6f}", "-i", str(path), "-t", f"{span + 2.0 / dec_fps + 0.5:.6f}",
               "-an", "-vf", vf, "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
        n_dec = int(span * dec_fps) + 4 if retimed else len(gs)
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        reader = _FramePipe(proc, cw * ch * 3, n_dec)
        frames = iter(reader)
        shift = np.array([cx, cy], dtype=np.float64)
        buf: list = []                    # recent decoded frames (times are monotonic: a short window suffices)
        state = {"base": 0}               # decoded index of buf[0]

        def decoded(i: int):
            while state["base"] + len(buf) <= i:
                raw = next(frames, None)
                if raw is None:
                    return buf[-1] if buf else None
                buf.append(np.frombuffer(raw, dtype=np.uint8).reshape(ch, cw, 3))
                if len(buf) > 6:
                    buf.pop(0)
                    state["base"] += 1
            return buf[max(0, i - state["base"])] if buf else None
        try:
            last = None
            for j, g in enumerate(gs):
                if retimed:
                    pos = (times[j] - lo) * dec_fps
                    i0 = int(np.floor(pos))
                    cur = decoded(i0)
                    frac = pos - i0
                    if cur is not None and frac > 0.15:          # slow motion: blend the two source frames
                        nxt = decoded(i0 + 1)
                        if nxt is not None and nxt is not cur:
                            cur = cv2.addWeighted(cur, 1 - frac, nxt, frac, 0)
                else:
                    cur = decoded(j)
                if cur is None:
                    if last is None:
                        err = proc.stderr.read().decode(errors="replace")[-400:]
                        raise P1MError(f"Could not decode {path} at {lo:.2f}s: {err}")
                    cur = last
                last = cur
                M = mats[j].copy()
                M[:, 2] += M[:, :2] @ shift  # crop offset: window pixel (u, v) = decoded (u + cx, v + cy)
                out = cv2.warpAffine(cur, M, (self.w, self.h), flags=self.interp,
                                     borderMode=cv2.BORDER_CONSTANT, borderValue=self.bg)
                yield g, out, {"clip": clip.id, "source": clip.source, "src_t": times[j], "M": mats[j],
                               "dw": dw, "dh": dh}
        finally:
            proc.kill()
            proc.wait()
            reader.close()

    def clip_frames(self, with_info: bool = False):
        """Yield (global_frame_index, BGR frame) for the whole timeline; with_info=True yields a third item:
        {clip, source, src_t, M (2x3, decoded-frame px -> output px), dw, dh} - the exact transform used for this
        frame, so masks and tracked graphics can be mapped into the same output space.
        P4: clip transitions are blended inside a window centred on each cut (handles from both clips; the
        timeline does not change); during a transition the info of the dominant clip is reported."""
        from .transitions import apply as apply_transition
        tl, fps = self.tl, self.tl.output.fps
        starts, t = [], 0.0
        for clip in tl.clips:
            starts.append((round(t * fps), round((t + clip.duration) * fps), t))
            t += clip.duration
        halves = []                       # frames on each side of the cut after clip k
        for k, clip in enumerate(tl.clips):
            tr = clip.transition
            if tr is None or k == len(tl.clips) - 1:
                halves.append(0)
                continue
            na = starts[k][1] - starts[k][0]
            nb = starts[k + 1][1] - starts[k + 1][0]
            halves.append(max(0, min(round(tr.duration * fps / 2), na // 2, nb // 2)))
        pending: dict = {}                # outgoing-window frames of the previous clip, by global frame
        win = None                        # (window start, length, transition)
        for k, clip in enumerate(tl.clips):
            f0, f1, t0 = starts[k]
            n = f1 - f0
            if n <= 0:
                continue
            pre = halves[k - 1] if k > 0 else 0
            post = halves[k]
            for g, frame, info in self._clip_stream(clip, f0, n, pre, post, t0):
                if win is not None and g in pending:
                    a_frame, a_info = pending.pop(g)
                    ws, wl, tr = win
                    w = (g - ws + 0.5) / wl
                    frame = apply_transition(tr.kind, a_frame, frame, w, step=g - ws, color=tr.color)
                    info = a_info if w < 0.5 else info
                elif post and g >= f1 - post:
                    pending[g] = (frame, info)
                    continue
                yield (g, frame, info) if with_info else (g, frame)
            if post:
                win = (f1 - post, 2 * post, clip.transition)
            else:
                pending.clear()
                win = None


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
