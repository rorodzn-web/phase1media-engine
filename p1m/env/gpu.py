"""GPU runtime helpers shared by every CUDA-using module (faster-whisper/CTranslate2, SAM 2/PyTorch, NVENC).

Windows: CTranslate2 loads cuBLAS/cuDNN (CUDA 12 / cuDNN 9) lazily by DLL name and does not ship them. The CUDA
build of PyTorch already bundles exactly those DLLs in ``torch/lib`` (and the optional ``nvidia-*-cu12`` wheels
put them in ``site-packages/nvidia/*/bin``), so we expose those folders instead of requiring a system-wide
CUDA Toolkit install. Linux/macOS need nothing here.
"""
from __future__ import annotations

import importlib.util
import os
import platform
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

_done = False


def _candidate_dll_dirs() -> list[Path]:
    dirs: list[Path] = []
    spec = importlib.util.find_spec("torch")
    if spec and spec.origin:
        dirs.append(Path(spec.origin).parent / "lib")
    spec = importlib.util.find_spec("nvidia")
    if spec and spec.submodule_search_locations:
        for root in spec.submodule_search_locations:
            dirs += sorted(Path(root).glob("*/bin"))
    return [d for d in dirs if d.is_dir()]


def ensure_cuda_dlls() -> list[str]:
    """Make CUDA 12 runtime DLLs findable on Windows. Idempotent; returns the directories added."""
    global _done
    if _done or platform.system() != "Windows":
        _done = True
        return []
    added = []
    for d in _candidate_dll_dirs():
        if any(d.glob("cublas64_*.dll")) or any(d.glob("cudnn64_*.dll")):
            os.add_dll_directory(str(d))  # for LoadLibraryEx(SEARCH_DEFAULT_DIRS) users
            os.environ["PATH"] = str(d) + os.pathsep + os.environ.get("PATH", "")  # for plain LoadLibrary
            added.append(str(d))
    _done = True
    return added


@lru_cache(maxsize=1)
def cuda_device_count() -> int:
    """CUDA devices visible to CTranslate2 (cheap; no torch import)."""
    try:
        import ctranslate2  # type: ignore
        return int(ctranslate2.get_cuda_device_count())
    except Exception:
        return 0


@lru_cache(maxsize=1)
def vulkan_is_software() -> bool:
    """True if FFmpeg's Vulkan device is a CPU implementation (Mesa lavapipe / llvmpipe, e.g. a cloud container with
    `mesa-vulkan-drivers`). libplacebo's contrast-recovery pass draws a grid of lines there (seen 2026-12-12)."""
    ff = shutil.which("ffmpeg")
    if not ff:
        return False
    try:
        p = subprocess.run([ff, "-hide_banner", "-v", "verbose", "-init_hw_device", "vulkan", "-f", "lavfi", "-i",
                            "color=black:s=64x64:d=0.04", "-f", "null", "-"], capture_output=True, timeout=30)
        sel = [ln for ln in p.stderr.decode("utf-8", "replace").splitlines() if "selected:" in ln]
        return bool(sel) and ("(software)" in sel[0] or "llvmpipe" in sel[0].lower())
    except Exception:
        return False


@lru_cache(maxsize=1)
def libplacebo_available() -> bool:
    """True if FFmpeg can init a Vulkan device and run the libplacebo filter (GPU HDR tonemapping)."""
    ff = shutil.which("ffmpeg")
    if not ff:
        return False
    try:
        p = subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-init_hw_device", "vulkan", "-f", "lavfi",
                            "-i", "color=black:s=64x64:d=0.1", "-vf", "libplacebo=colorspace=bt709:format=yuv420p",
                            "-f", "null", "-"], capture_output=True, timeout=30)
        return p.returncode == 0
    except Exception:
        return False


@lru_cache(maxsize=1)
def nvenc_available() -> bool:
    """True if FFmpeg has h264_nvenc AND an NVIDIA GPU can actually open an encoder session."""
    ff = shutil.which("ffmpeg")
    if not ff or not shutil.which("nvidia-smi"):
        return False
    try:
        p = subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                            "color=black:s=256x256:d=0.1", "-c:v", "h264_nvenc", "-f", "null", "-"],
                           capture_output=True, timeout=20)
        return p.returncode == 0
    except Exception:
        return False
