"""Hardware admission and deterministic ranking for opt-in inference."""
import csv
import subprocess
from datetime import datetime, timezone
from contextlib import contextmanager
from threading import Event, Lock, Thread
from time import monotonic

from backend.app.config import MODELS
from backend.app.inference import ProviderError
from benchmarks.thermal import gpu_state

# Conservative configured reserves in MiB, not measured model requirements.
LOAD_RESERVE = dict(zip(MODELS, (2304, 4096, 6912)))
KV_RESERVE_PER_2048 = 768
MAX_AGE = 8


def sample_gpu():
    temperature, throttled = gpu_state()
    result = subprocess.run(
        ["nvidia-smi", "--query-gpu=memory.total,memory.used,memory.free,utilization.gpu",
         "--format=csv,noheader,nounits"], check=True, capture_output=True, text=True, timeout=3,
    )
    rows = list(csv.reader(result.stdout.splitlines()))
    if len(rows) != 1 or len(rows[0]) != 4:
        raise ValueError("Expected one GPU with complete telemetry")
    total, used, free, utilization = map(int, rows[0])
    if not (0 <= used <= total and 0 <= free <= total and 0 <= utilization <= 100):
        raise ValueError("Invalid GPU measurements")
    return dict(temperature_c=temperature, throttled=throttled, total_mib=total,
                used_mib=used, free_mib=free, utilization_pct=utilization)


class ResourceMonitor:
    def __init__(self):
        self.lock = Lock()
        self.cooling = False
        self.stopped = False
        self.snapshot = None
        self.sampled = None
        self.active = 0
        self.monitor_fault = False

    def read(self, provider, fresh=False):
        with self.lock:
            age = monotonic() - self.sampled if self.sampled is not None else None
            interval = 1 if self.snapshot and (self.snapshot.get("temperature_c") or 0) >= 70 else 4
            if fresh or age is None or age >= interval:
                started = monotonic()
                snapshot = dict(timestamp=datetime.now(timezone.utc).isoformat(), resident=None,
                                temperature_c=None, throttled=None, total_mib=None, used_mib=None,
                                free_mib=None, utilization_pct=None, error=None)
                try:
                    snapshot.update(sample_gpu())
                    temperature = snapshot["temperature_c"]
                    if snapshot["throttled"] or temperature >= 85:
                        self.stopped = True
                    if temperature >= 80:
                        self.cooling = True
                    elif temperature <= 69:
                        self.cooling = False
                    residents = provider.request("GET", "/api/ps", timeout=3)["models"]
                    if not isinstance(residents, list):
                        raise ValueError("Invalid residency catalog")
                    snapshot["resident"] = [
                        dict(model=row["name"], vram_bytes=row.get("size_vram"), size_bytes=row.get("size"),
                             context=row.get("context_length"))
                        for row in residents
                    ]
                except (RuntimeError, OSError, subprocess.SubprocessError, ProviderError, ValueError, KeyError, TypeError) as exc:
                    snapshot["error"] = type(exc).__name__
                self.sampled, self.snapshot = started, snapshot
                age = monotonic() - started
            state = ("stopped" if self.stopped else "unavailable" if self.snapshot["error"] or self.monitor_fault else
                     "stale" if age >= MAX_AGE else "cooling" if self.cooling else
                     "watch" if self.snapshot["temperature_c"] >= 70 else "normal")
            return self.snapshot | {"state": state, "age_seconds": round(age, 2), "active_requests": self.active}

    @contextmanager
    def during_generation(self):
        stop = Event()

        def watch():
            while not stop.wait(1):
                try:
                    temperature, throttled = gpu_state()
                    with self.lock:
                        self.stopped |= throttled or temperature >= 85
                        if temperature >= 80:
                            self.cooling = True
                except (RuntimeError, OSError, ValueError, subprocess.SubprocessError):
                    with self.lock:
                        self.monitor_fault = True
                    return

        worker = Thread(target=watch, daemon=True)
        worker.start()
        try:
            yield
        except ProviderError as exc:
            if exc.code in {"ollama_timeout", "ollama_unreachable", "provider_error", "upstream_unconfirmed"}:
                with self.lock:
                    self.monitor_fault = True
            raise
        finally:
            stop.set()
            worker.join()



def eligibility(snapshot, installed, context):
    residents = {item["model"]: item for item in snapshot["resident"] or []}
    result = {}
    for model in MODELS:
        resident = model in residents
        reserve = (context * KV_RESERVE_PER_2048 + 2047) // 2048
        info = residents.get(model, {})
        fully_resident = (info.get("size_bytes") and info.get("vram_bytes") is not None
                          and info["vram_bytes"] >= info["size_bytes"])
        if not fully_resident:
            reserve += LOAD_RESERVE[model]
        reason = ("not_installed" if model not in installed else
                  snapshot["state"] if snapshot["state"] not in {"normal", "watch"} else
                  "insufficient_vram" if snapshot["free_mib"] < reserve else None)
        result[model] = dict(eligible=reason is None, reason=reason, resident=resident, reserve_mib=reserve)
    return result


def choose_model(decisions, recommendation, mode, prefer_latency):
    eligible = [model for model in MODELS if decisions[model]["eligible"]]
    if not eligible:
        return None
    if mode == "quality":
        return eligible[-1]
    if mode == "balanced" and recommendation in eligible and not prefer_latency:
        return recommendation
    return min(eligible, key=lambda model: (not decisions[model]["resident"], MODELS.index(model))) if (
        mode == "balanced" or prefer_latency
    ) else eligible[0]
