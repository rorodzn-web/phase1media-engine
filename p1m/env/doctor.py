"""Inspect the host machine and recommend model configurations."""
from __future__ import annotations

import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .gpu import cuda_device_count, nvenc_available


def _cmd(args: list[str], timeout: float = 10) -> str:
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return (p.stdout or p.stderr).strip()
    except Exception:
        return ""


def _ram_gb() -> float:
    try:
        import psutil  # type: ignore
        return round(psutil.virtual_memory().total / 2**30, 1)
    except Exception:
        pass
    if Path("/proc/meminfo").exists():
        m = re.search(r"MemTotal:\s+(\d+)", Path("/proc/meminfo").read_text())
        return round(int(m.group(1)) / 2**20, 1) if m else 0.0
    if platform.system() == "Darwin":
        out = _cmd(["sysctl", "-n", "hw.memsize"])
        return round(int(out) / 2**30, 1) if out.isdigit() else 0.0
    if platform.system() == "Windows":
        out = _cmd(["powershell", "-NoProfile", "-Command",
                    "(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory"])
        return round(int(out) / 2**30, 1) if out.strip().isdigit() else 0.0
    return 0.0


def _gpus() -> list[dict]:
    gpus: list[dict] = []
    if shutil.which("nvidia-smi"):
        out = _cmd(["nvidia-smi", "--query-gpu=name,memory.total,driver_version",
                    "--format=csv,noheader,nounits"])
        for line in out.splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 2 and parts[1].replace(".", "").isdigit():
                gpus.append({"vendor": "nvidia", "name": parts[0], "vram_gb": round(float(parts[1]) / 1024, 1),
                             "driver": parts[2] if len(parts) > 2 else ""})
    if platform.system() == "Darwin":
        out = _cmd(["system_profiler", "SPDisplaysDataType"])
        for name in re.findall(r"Chipset Model: (.+)", out):
            gpus.append({"vendor": "apple", "name": name.strip(), "vram_gb": None, "unified_memory": True})
    if shutil.which("rocm-smi"):
        gpus.append({"vendor": "amd", "name": _cmd(["rocm-smi", "--showproductname"])[:120], "vram_gb": None})
    return gpus


def _version(tool: str) -> str | None:
    if tool == "python":
        return f"Python {platform.python_version()} ({sys.executable})"
    exe = shutil.which(tool)  # full path: Windows can't CreateProcess a bare .cmd/.ps1 shim such as npm
    if not exe:
        return None
    out = _cmd([exe, "-version" if tool.startswith("ff") else "--version"])
    return (out.splitlines() or ["installed (version unknown)"])[0][:100]


def _cpu_name() -> str:
    if Path("/proc/cpuinfo").exists():
        return _cmd(["sh", "-c", "grep -m1 'model name' /proc/cpuinfo | cut -d: -f2"])
    if platform.system() == "Darwin":
        return _cmd(["sysctl", "-n", "machdep.cpu.brand_string"])
    if platform.system() == "Windows":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                return str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
        except OSError:
            pass
    return platform.processor()


PY_MODULES = ["numpy", "cv2", "scipy", "PIL", "pydantic", "jsonschema", "click", "faster_whisper",
              "ctranslate2", "torch", "mediapipe", "scenedetect", "sam2", "pytest"]


def inspect() -> dict:
    disk = shutil.disk_usage(Path.cwd())
    ff_encoders = _cmd(["ffmpeg", "-hide_banner", "-encoders"]) if shutil.which("ffmpeg") else ""
    ff_filters = _cmd(["ffmpeg", "-hide_banner", "-filters"]) if shutil.which("ffmpeg") else ""
    report = {
        "os": f"{platform.system()} {platform.release()}",
        "os_pretty": (_cmd(["sh", "-c", ". /etc/os-release 2>/dev/null && echo $PRETTY_NAME"])
                      if Path("/etc/os-release").exists() else "") or platform.platform(),
        "arch": platform.machine(),
        "cpu": _cpu_name(),
        "cpu_count": os.cpu_count(),
        "ram_gb": _ram_gb(),
        "disk_free_gb": round(disk.free / 2**30, 1),
        "gpus": _gpus(),
        "tools": {t: _version(t) for t in ["ffmpeg", "ffprobe", "node", "npm", "python", "git"]},
        "ffmpeg_features": {
            "libx264": "libx264" in ff_encoders, "libx265": "libx265" in ff_encoders,
            "prores_ks": "prores_ks" in ff_encoders, "h264_nvenc": "h264_nvenc" in ff_encoders,
            "h264_videotoolbox": "h264_videotoolbox" in ff_encoders,
            "libass": " ass " in ff_filters, "lut3d": "lut3d" in ff_filters, "zscale": "zscale" in ff_filters,
            "loudnorm": "loudnorm" in ff_filters, "sidechaincompress": "sidechaincompress" in ff_filters,
            "scdet": " scdet " in ff_filters,
        },
        "python_modules": {m: importlib.util.find_spec(m) is not None for m in PY_MODULES},
        "nvenc_usable": nvenc_available(),
        "cuda_for_whisper": cuda_device_count() > 0,
        "remotion_installed": (Path(__file__).resolve().parents[2] / "remotion" / "node_modules" / "remotion").exists(),
    }
    report["recommendations"] = recommend(report)
    return report


def recommend(r: dict) -> dict:
    nv = [g for g in r["gpus"] if g["vendor"] == "nvidia"]
    vram = max((g["vram_gb"] or 0) for g in nv) if nv else 0
    apple = any(g["vendor"] == "apple" for g in r["gpus"])
    rec: dict = {}
    if vram >= 8:
        rec["whisper"] = {"model": "large-v3", "device": "cuda", "compute_type": "float16"}
    elif vram >= 4:
        rec["whisper"] = {"model": "medium.en", "device": "cuda", "compute_type": "int8_float16"}
    elif r["ram_gb"] >= 16:
        rec["whisper"] = {"model": "medium.en", "device": "cpu", "compute_type": "int8"}
    else:
        rec["whisper"] = {"model": "small.en", "device": "cpu", "compute_type": "int8"}
    # measured (RTX 3070 Ti 8 GB, 1080p, bf16, frames offloaded to RAM): large 6.2 fps / 1.4 GB peak,
    # base_plus 10 fps / 0.8 GB -> large for final masks, base_plus for quick previews
    if vram >= 8:
        rec["sam2"] = {"checkpoint": "sam2.1_hiera_large", "device": "cuda", "preview_checkpoint":
                       "sam2.1_hiera_base_plus", "offload_video_to_cpu": r["ram_gb"] >= 32}
    elif vram >= 6:
        rec["sam2"] = {"checkpoint": "sam2.1_hiera_base_plus", "device": "cuda", "offload_video_to_cpu": True}
    elif apple:
        rec["sam2"] = {"checkpoint": "sam2.1_hiera_small", "device": "mps"}
    else:
        rec["sam2"] = {"checkpoint": "sam2.1_hiera_small", "device": "cpu", "fallback": "sam2.1_hiera_tiny",
                       "note": "CPU (cloud routine) default; masks only the ranges depth effects need and are "
                               "cached, so revisions reuse them. P1M_SAM2_CPU_MODEL=tiny for faster drafts"}
    if r["ffmpeg_features"].get("h264_nvenc") and nv and not r.get("nvenc_usable"):
        rec["warning_nvenc"] = ("FFmpeg has NVENC but cannot open an encoder session - usually the NVIDIA driver "
                                "is older than this FFmpeg's NVENC API needs (FFmpeg 9.x needs driver >= 610). "
                                "Update the driver or drafts stay on libx264.")
    if r.get("nvenc_usable"):
        rec["draft_encoder"] = "h264_nvenc"
    elif r["ffmpeg_features"].get("h264_videotoolbox"):
        rec["draft_encoder"] = "h264_videotoolbox"
    else:
        rec["draft_encoder"] = "libx264 (preset veryfast)"
    rec["final_encoder"] = "libx264 (preset slow, CRF 17)"
    rec["proxy_height"] = 720 if (r["cpu_count"] or 1) <= 4 else 1080
    rec["render_workers"] = max(1, min(4, (r["cpu_count"] or 2) // 2))
    if r["disk_free_gb"] < 50:
        rec["warning_disk"] = f"Only {r['disk_free_gb']} GB free; 4K proxies/masks/renders need room."
    if r["ram_gb"] < 12:
        rec["warning_ram"] = "Under 12 GB RAM: render 4K finals one at a time and prefer proxies for drafts."
    return rec


def format_report(r: dict) -> str:
    lines = [f"OS: {r['os_pretty']} ({r['arch']})", f"CPU: {r['cpu'].strip()} x{r['cpu_count']}",
             f"RAM: {r['ram_gb']} GB   Free disk: {r['disk_free_gb']} GB",
             "GPU: " + (", ".join(f"{g['name']} ({g['vram_gb']} GB)" for g in r["gpus"]) or "none detected")]
    lines.append("Tools: " + ", ".join(f"{k}={'yes' if v else 'MISSING'}" for k, v in r["tools"].items()))
    lines.append("FFmpeg: " + ", ".join(f"{k}={'y' if v else 'n'}" for k, v in r["ffmpeg_features"].items()))
    lines.append("Python: " + ", ".join(f"{k}={'y' if v else 'n'}" for k, v in r["python_modules"].items()))
    lines.append(f"Remotion installed: {r['remotion_installed']}   NVENC usable: {r.get('nvenc_usable')}   "
                 f"CUDA for Whisper: {r.get('cuda_for_whisper')}")
    lines.append("Recommendations: " + json.dumps(r["recommendations"], indent=2))
    return "\n".join(lines)
