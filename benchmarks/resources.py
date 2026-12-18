"""Opt-in Linux host sensors. No usernames, command lines, serials or credentials."""
import os
import math
from pathlib import Path
import statistics
import subprocess
import threading
import time


def cpu_ticks(text):
    parts = text.splitlines()[0].split()
    if not parts or parts[0] != 'cpu' or len(parts) < 5:
        raise ValueError('Invalid /proc/stat')
    values = [int(x) for x in parts[1:9]]  # exclude guest counters already in user/nice
    if any(x < 0 for x in values):
        raise ValueError('Negative ticks')
    return sum(values), values[3] + (values[4] if len(values) > 4 else 0)


def memory_bytes(text):
    fields = {}
    for line in text.splitlines():
        parts = line.replace(':', '').split()
        if parts and parts[0] in ('MemTotal', 'MemAvailable') and len(parts) == 3 and parts[2] == 'kB':
            fields[parts[0]] = int(parts[1]) * 1024
    total, available = fields['MemTotal'], fields['MemAvailable']
    if not 0 <= available <= total:
        raise ValueError('Invalid memory counters')
    return total - available


def gpu_values(text):
    rows = [[float(v.strip()) for v in line.split(',')] for line in text.splitlines() if line.strip()]
    if not rows or any(len(row) != 2 or any(not math.isfinite(v) for v in row) or not 0 <= row[0] <= 100 or row[1] < 0 for row in rows):
        raise ValueError('Invalid GPU counters')
    return {'gpu_utilization_percent': statistics.mean(row[0] for row in rows),
            'gpu_memory_bytes': sum(row[1] * 1024 * 1024 for row in rows)}


def snapshot(previous=None, proc=Path('/proc'), pid=None):
    values = {k: None for k in ('cpu_percent', 'system_memory_bytes', 'process_rss_bytes',
                              'gpu_utilization_percent', 'gpu_memory_bytes')}
    ticks = None
    try:
        ticks = cpu_ticks((proc/'stat').read_text())
        if previous is not None and ticks[0] > previous[0]:
            busy = 100 * (1 - (ticks[1]-previous[1])/(ticks[0]-previous[0]))
            if 0 <= busy <= 100:
                values['cpu_percent'] = busy
    except (OSError, ValueError, IndexError):
        pass
    try:
        values['system_memory_bytes'] = memory_bytes((proc/'meminfo').read_text())
    except (OSError, ValueError, KeyError):
        pass
    if pid is not None:
        try:
            rss = int((proc/str(pid)/'statm').read_text().split()[1]) * os.sysconf('SC_PAGE_SIZE')
            values['process_rss_bytes'] = rss if rss >= 0 else None
        except (OSError, ValueError, IndexError):
            pass
    try:
        result = subprocess.run(['nvidia-smi', '--query-gpu=utilization.gpu,memory.used', '--format=csv,noheader,nounits'],
                                capture_output=True, text=True, timeout=2, check=False)
        if result.returncode == 0:
            values.update(gpu_values(result.stdout))
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return values, ticks


def aggregate(samples):
    keys = ('cpu_percent', 'system_memory_bytes', 'process_rss_bytes', 'gpu_utilization_percent', 'gpu_memory_bytes')
    result = {}
    for key in keys:
        values = [sample[key] for sample in samples if sample.get(key) is not None]
        result[key] = {'available_samples': len(values), 'mean': statistics.mean(values) if values else None,
                       'peak': max(values) if values else None}
    return result


class Sampler:
    def __init__(self, interval=1.0, pid=None):
        if interval < 0.1 or pid is not None and (type(pid) is not int or pid <= 0):
            raise ValueError('Invalid sampling interval or PID')
        self.interval, self.pid = interval, pid
        self.samples, self.baseline = [], []
        self.previous = None
        self.stop = threading.Event()
        self.thread = None

    def take(self, target):
        sample, self.previous = snapshot(self.previous, pid=self.pid)
        target.append(sample)

    def idle(self):
        for index in range(3):
            self.take(self.baseline)
            if index < 2:
                time.sleep(self.interval)

    def __enter__(self):
        self.started = time.monotonic()
        self.take(self.samples)
        def loop():
            while not self.stop.wait(self.interval):
                self.take(self.samples)
        self.thread = threading.Thread(target=loop, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stop.set()
        self.thread.join()
        self.take(self.samples)
        self.elapsed = time.monotonic() - self.started

    def report(self):
        return {'interval_seconds': self.interval, 'elapsed_seconds': self.elapsed, 'samples': len(self.samples),
                'idle': aggregate(self.baseline), 'active': aggregate(self.samples),
                'scope': 'Host CPU/RAM and aggregate GPU; optional single PID RSS. Other workloads contribute; no process attribution implied.'}
