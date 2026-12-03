import os
import threading
import time
from typing import Any, Dict
from urllib.parse import urlparse

import psutil

from core.config import settings


def apply_offline_environment() -> None:
    """Enforce offline environment variables so HuggingFace/Chroma/Transformers never phone home."""
    if settings.OFFLINE_MODE and not settings.ALLOW_EXTERNAL_NETWORK:
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        os.environ["HF_DATASETS_OFFLINE"] = "1"
        os.environ["ANONYMIZED_TELEMETRY"] = "False"
        os.environ["CHROMA_TELEMETRY"] = "False"


def is_local_url(url: str) -> bool:
    """Verify that a URL targets localhost/127.0.0.1 only."""
    parsed = urlparse(url)
    return parsed.hostname in ("127.0.0.1", "localhost", "::1")


class ResourceManager:
    """Monitors Apple Silicon unified memory, disk space, and coordinates heavy AI workloads."""

    def __init__(self) -> None:
        self._workload_lock = threading.Lock()
        self._active_workload: str | None = None  # e.g., "inference" or "training"

    def get_system_stats(self) -> Dict[str, Any]:
        vm = psutil.virtual_memory()
        disk = psutil.disk_usage(str(settings.BASE_DIR))
        swap = psutil.swap_memory()
        return {
            "ram_total_gb": round(vm.total / (1024 ** 3), 2),
            "ram_used_gb": round(vm.used / (1024 ** 3), 2),
            "ram_available_gb": round(vm.available / (1024 ** 3), 2),
            "ram_percent": round(vm.percent, 1),
            "swap_used_gb": round(swap.used / (1024 ** 3), 2),
            "disk_total_gb": round(disk.total / (1024 ** 3), 2),
            "disk_free_gb": round(disk.free / (1024 ** 3), 2),
            "disk_percent": round(disk.percent, 1),
            "cpu_percent": psutil.cpu_percent(interval=0.1),
            "active_workload": self._active_workload,
            "memory_pressure": self._memory_pressure_level(vm.percent),
            "timestamp": time.time(),
        }

    @staticmethod
    def _memory_pressure_level(ram_percent: float) -> str:
        if ram_percent >= settings.RAM_CRITICAL_PERCENT:
            return "critical"
        if ram_percent >= settings.RAM_WARNING_PERCENT:
            return "warning"
        return "normal"

    def check_can_run(self, required_free_gb: float = 1.5) -> tuple[bool, str]:
        stats = self.get_system_stats()
        if stats["disk_free_gb"] < settings.MIN_FREE_DISK_GB:
            return False, f"Low disk space: {stats['disk_free_gb']} GB free (min {settings.MIN_FREE_DISK_GB} GB)."
        if stats["ram_percent"] >= settings.RAM_CRITICAL_PERCENT:
            return False, f"Critical RAM usage: {stats['ram_percent']}%. Unload active models before continuing."
        if stats["ram_available_gb"] < required_free_gb:
            return False, f"Only {stats['ram_available_gb']} GB RAM available; {required_free_gb} GB needed."
        return True, "OK"

    def acquire_workload(self, name: str) -> tuple[bool, str]:
        if not self._workload_lock.acquire(blocking=False):
            return False, f"Busy with active workload: {self._active_workload}"
        self._active_workload = name
        return True, "Acquired"

    def release_workload(self) -> None:
        self._active_workload = None
        if self._workload_lock.locked():
            self._workload_lock.release()


resource_manager = ResourceManager()
