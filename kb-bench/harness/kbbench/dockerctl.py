"""Docker Compose control and footprint measurement.

Runs on the benchmark host. Every platform stack is brought up and torn down
through here so that deploy timing and resource sampling are measured
identically for all of them.
"""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

import urllib.error
import urllib.request

from .types import ResourceSample

_COMPOSE = ("docker", "compose")


class DockerError(RuntimeError):
    pass


def _run(args: tuple[str, ...] | list[str], cwd: Path | None = None,
         timeout: float = 1800.0) -> str:
    """Run a command and return stdout, raising with full context on failure."""
    try:
        proc = subprocess.run(
            args,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise DockerError(f"timed out after {timeout}s: {' '.join(args)}") from exc

    if proc.returncode != 0:
        raise DockerError(
            f"command failed ({proc.returncode}): {' '.join(args)}\n"
            f"stdout: {proc.stdout.strip()}\n"
            f"stderr: {proc.stderr.strip()}"
        )
    return proc.stdout


def compose_up(compose_dir: Path, env_file: Path | None = None) -> float:
    """Start a stack and return seconds spent in `up`.

    This is the deploy cost a user actually pays, image pull included, which is
    why images are not pre-pulled before timing starts.
    """
    args = list(_COMPOSE)
    if env_file is not None:
        args += ["--env-file", str(env_file)]
    args += ["up", "-d", "--wait-timeout", "900"]

    started = time.monotonic()
    _run(args, cwd=compose_dir)
    return time.monotonic() - started


def compose_down(compose_dir: Path, remove_volumes: bool = True) -> None:
    """Stop a stack and, by default, delete its data so the next run is clean."""
    args = list(_COMPOSE) + ["down", "--remove-orphans"]
    if remove_volumes:
        args.append("--volumes")
    _run(args, cwd=compose_dir, timeout=600.0)


def compose_services(compose_dir: Path) -> tuple[str, ...]:
    """List the service names a stack defines."""
    out = _run(list(_COMPOSE) + ["config", "--services"], cwd=compose_dir, timeout=120.0)
    return tuple(line.strip() for line in out.splitlines() if line.strip())


def compose_container_ids(compose_dir: Path) -> tuple[str, ...]:
    out = _run(list(_COMPOSE) + ["ps", "-q"], cwd=compose_dir, timeout=120.0)
    return tuple(line.strip() for line in out.splitlines() if line.strip())


def compose_image_bytes(compose_dir: Path) -> int:
    """Total on-disk size of the images this stack uses.

    Shared base layers are counted once per image by Docker, so this slightly
    overstates combined disk use. It is reported as an image-size figure rather
    than a disk-usage figure for that reason.
    """
    out = _run(
        list(_COMPOSE) + ["images", "--format", "json"],
        cwd=compose_dir,
        timeout=120.0,
    )
    total = 0
    seen: set[str] = set()
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        rows = row if isinstance(row, list) else [row]
        for entry in rows:
            key = str(entry.get("ID") or entry.get("Id") or "")
            size = entry.get("Size")
            if key and key not in seen and isinstance(size, int):
                seen.add(key)
                total += size
    return total


def sample_resources(container_ids: tuple[str, ...]) -> ResourceSample:
    """Take one reading across a stack's containers.

    `docker stats --no-stream` is a point sample; the caller polls it on an
    interval and aggregates, rather than trusting any single reading.
    """
    if not container_ids:
        return ResourceSample(at=time.time(), mem_bytes=0, cpu_percent=0.0,
                              container_count=0)

    out = _run(
        ["docker", "stats", "--no-stream", "--format",
         "{{.MemUsage}}|{{.CPUPerc}}", *container_ids],
        timeout=120.0,
    )

    mem_total = 0
    cpu_total = 0.0
    counted = 0
    for line in out.splitlines():
        line = line.strip()
        if not line or "|" not in line:
            continue
        mem_field, cpu_field = line.split("|", 1)
        mem_total += _parse_mem(mem_field.split("/")[0].strip())
        cpu_total += _parse_percent(cpu_field.strip())
        counted += 1

    return ResourceSample(
        at=time.time(),
        mem_bytes=mem_total,
        cpu_percent=round(cpu_total, 2),
        container_count=counted,
    )


_UNITS = {
    "b": 1,
    "kb": 10**3, "kib": 2**10,
    "mb": 10**6, "mib": 2**20,
    "gb": 10**9, "gib": 2**30,
    "tb": 10**12, "tib": 2**40,
}


def _parse_mem(value: str) -> int:
    """Convert a `docker stats` memory string such as '1.53GiB' to bytes."""
    text = value.strip().lower()
    for unit in sorted(_UNITS, key=len, reverse=True):
        if text.endswith(unit):
            number = text[: -len(unit)].strip()
            try:
                return int(float(number) * _UNITS[unit])
            except ValueError:
                return 0
    return 0


def _parse_percent(value: str) -> float:
    try:
        return float(value.rstrip("%").strip())
    except ValueError:
        return 0.0


def wait_http(url: str, timeout_s: float = 900.0, interval_s: float = 3.0,
              expect_status: tuple[int, ...] = (200, 401, 403)) -> float:
    """Block until a URL responds, returning seconds waited.

    401 and 403 count as ready: several platforms answer their health route
    only once authenticated, and a refusal still proves the server is serving.
    """
    deadline = time.monotonic() + timeout_s
    started = time.monotonic()
    last_error = "no attempt made"

    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=10) as resp:
                if resp.status in expect_status:
                    return time.monotonic() - started
                last_error = f"status {resp.status}"
        except urllib.error.HTTPError as exc:
            if exc.code in expect_status:
                return time.monotonic() - started
            last_error = f"HTTP {exc.code}"
        except Exception as exc:  # connection refused while starting
            last_error = type(exc).__name__
        time.sleep(interval_s)

    raise DockerError(f"{url} not ready within {timeout_s}s (last: {last_error})")
