import os
import platform
import shutil
import subprocess
from dataclasses import asdict, dataclass

from ...config import settings


@dataclass(frozen=True)
class HardwareProfile:
    os: str
    cpu_count: int
    memory_gb: float | None
    ffmpeg_available: bool
    ffprobe_available: bool
    piper_available: bool
    whisper_available: bool
    nvidia_gpu: bool
    intel_quicksync: bool
    amf_gpu: bool
    encoders: list[str]
    optional_tools: dict[str, bool]
    recommended_codec: str
    software_rendering_required: bool


def _memory_gb() -> float | None:
    try:
        if os.name == "nt":
            import ctypes

            class MemoryStatusEx(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = MemoryStatusEx()
            status.dwLength = ctypes.sizeof(status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return round(status.ullTotalPhys / 1024**3, 1)
        return round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3, 1)
    except (AttributeError, OSError, ValueError):
        return None


def detect_hardware() -> HardwareProfile:
    ffmpeg = shutil.which(settings.ffmpeg_path)
    ffprobe = shutil.which(settings.ffprobe_path)
    encoders: list[str] = []
    if ffmpeg:
        result = subprocess.run(
            [settings.ffmpeg_path, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        encoders = [line.split()[1] for line in result.stdout.splitlines() if len(line.split()) >= 2]
    nvidia = shutil.which("nvidia-smi") is not None and "h264_nvenc" in encoders
    intel = "h264_qsv" in encoders
    amd = "h264_amf" in encoders
    if "h264_nvenc" in encoders:
        recommended = "h264_nvenc"
    elif "h264_qsv" in encoders:
        recommended = "h264_qsv"
    elif "h264_amf" in encoders:
        recommended = "h264_amf"
    else:
        recommended = "libx264"
    memory = _memory_gb()
    software_required = recommended == "libx264" or (memory is not None and memory < 8)
    return HardwareProfile(
        os=f"{platform.system()} {platform.release()}",
        cpu_count=os.cpu_count() or 1,
        memory_gb=memory,
        ffmpeg_available=bool(ffmpeg),
        ffprobe_available=bool(ffprobe),
        piper_available=bool(shutil.which(settings.piper_path)),
        whisper_available=bool(shutil.which(settings.whisper_path)),
        nvidia_gpu=nvidia,
        intel_quicksync=intel,
        amf_gpu=amd,
        encoders=encoders,
        optional_tools={
            tool: bool(shutil.which(binary))
            for tool, binary in {
                "kdenlive": "kdenlive",
                "shotcut": "shotcut",
                "blender": "blender",
                "gimp": "gimp",
                "imagemagick": "magick",
                "audacity": "audacity",
            }.items()
        },
        recommended_codec=recommended,
        software_rendering_required=software_required,
    )


def hardware_dict() -> dict:
    return asdict(detect_hardware())
