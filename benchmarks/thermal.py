"""Fail closed between benchmark requests when GPU cooling is insufficient."""

import re
import subprocess
from time import monotonic, sleep


def gpu_state():
    try:
        result = subprocess.run(["nvidia-smi", "-q", "-d", "TEMPERATURE,PERFORMANCE"],
                                check=True, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeError("GPU thermal monitoring is unavailable") from error
    temperatures = [int(value) for value in re.findall(r"GPU Current Temp\s*:\s*(\d+) C", result.stdout)]
    throttles = re.findall(r"(?:SW|HW) Thermal Slowdown\s*:\s*(Active|Not Active)", result.stdout)
    if not temperatures or not throttles:
        raise RuntimeError("GPU temperature or thermal reason unavailable")
    return max(temperatures), "Active" in throttles


class ThermalGuard:
    def __init__(self, limit=80, cool_to=72, interval=5, max_wait=45, batch=12, pause=12):
        if not 0 < cool_to < limit <= 85 or min(interval, max_wait, batch) < 1 or pause < 0:
            raise ValueError("Invalid thermal guard configuration")
        self.limit, self.cool_to, self.interval, self.max_wait = limit, cool_to, interval, max_wait
        self.batch, self.pause, self.completed = batch, pause, 0
        self.peak = 0

    def before_request(self):
        if self.completed and self.completed % self.batch == 0:
            sleep(self.pause)
        deadline = monotonic() + self.max_wait
        cooling = False
        while True:
            temperature, throttled = gpu_state()
            self.peak = max(self.peak, temperature)
            if not throttled and (temperature <= self.cool_to if cooling else temperature < self.limit):
                self.completed += 1
                return
            if not cooling:
                print(f"Cooling pause at {temperature} C (thermal throttling={throttled})", flush=True)
            cooling = True
            if monotonic() >= deadline:
                raise RuntimeError("Cooling insufficient. Check GPU cooling before resuming.")
            sleep(min(self.interval, max(0, deadline - monotonic())))
