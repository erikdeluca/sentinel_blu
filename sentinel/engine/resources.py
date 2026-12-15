"""Machine-aware resource budget shared by the launcher, benchmark, runner and gates (RUN_SETUP.md section 6).

Defaults reproduce the Task 22 scope (5 GiB memory, 1 GiB swap) so an unset environment changes nothing.
Environment overrides (all optional):
  SENTINEL_MEMORY_MAX_GIB     cgroup MemoryMax in GiB (default 5)
  SENTINEL_CPU_QUOTA_PERCENT  cgroup CPUQuota in percent (default (nproc - 1) * 100)
  SENTINEL_WORKER_SWEEP       comma-separated benchmark worker counts (default: sized to the machine)
The admission rule is unchanged: a worker count is admissible only if its benchmark peak stays below 80 % of the cap.
"""
import math
import os

GIB = 2**30
PAGE = 4096
DEFAULT_MEMORY_GIB = 5
SWAP_MAX_BYTES = GIB
ADMISSIBLE_FRACTION = .8
# Task 22 benchmarked these counts; machine-sized sweeps keep the ones that fit and add the top count.
STANDARD_COUNTS = (1, 2, 4, 8, 12, 14, 16, 24, 32, 48, 64)
# A full pilot is 3 cases x 7 sectors = 21 tasks; more workers than tasks cannot help.
MAX_USEFUL_WORKERS = 21
# Budget recorded by benchmarks and gates written before this module existed (Task 19/22 scope).
LEGACY = dict(memory_max_bytes=5 * GIB, memory_swap_max_bytes=SWAP_MAX_BYTES)


def cpu_count():
    return os.cpu_count() or 1


def _env_number(name, cast):
    raw = os.environ.get(name, '').strip()
    if not raw:
        return None
    try:
        value = cast(raw)
    except ValueError:
        raise ValueError(f'{name} must be a positive number, got {raw!r}') from None
    if not (math.isfinite(value) and value > 0):
        raise ValueError(f'{name} must be a positive finite number, got {raw!r}')
    return value


def worker_sweep(nproc=None):
    """Benchmark worker counts for this machine, ascending and unique."""
    override = os.environ.get('SENTINEL_WORKER_SWEEP', '').strip()
    if override:
        try:
            counts = sorted({int(x) for x in override.split(',') if x.strip()})
        except ValueError:
            raise ValueError(f'SENTINEL_WORKER_SWEEP must be comma-separated integers, got {override!r}') from None
        if not counts or counts[0] < 1:
            raise ValueError('SENTINEL_WORKER_SWEEP needs at least one count, all >= 1')
        return counts
    top = min(max((nproc or cpu_count()) - 1, 1), MAX_USEFUL_WORKERS)
    return sorted({w for w in STANDARD_COUNTS if w <= top} | {top})


def budget(nproc=None):
    """Return the configured budget as plain JSON-serialisable values."""
    nproc = nproc or cpu_count()
    memory_gib = _env_number('SENTINEL_MEMORY_MAX_GIB', float) or DEFAULT_MEMORY_GIB
    memory = int(memory_gib * GIB) // PAGE * PAGE  # cgroup memory.max is page-aligned
    if memory < GIB:
        raise ValueError('SENTINEL_MEMORY_MAX_GIB must be at least 1')
    cpu = _env_number('SENTINEL_CPU_QUOTA_PERCENT', int) or max(nproc - 1, 1) * 100
    return dict(memory_max_bytes=memory, memory_swap_max_bytes=SWAP_MAX_BYTES, cpu_quota_percent=cpu, nproc=nproc,
                admissible_fraction=ADMISSIBLE_FRACTION, admissible_peak_bytes=int(ADMISSIBLE_FRACTION * memory),
                worker_sweep=worker_sweep(nproc))


def expected_cgroup(b):
    """cgroup v2 file values that a systemd scope with this budget produces."""
    return {'memory.max': str(b['memory_max_bytes']), 'memory.swap.max': str(b['memory_swap_max_bytes']),
            'cpu.max': f"{b['cpu_quota_percent'] * 1000} 100000"}


def cgroup_mismatches(values, b, keys=('memory.max', 'memory.swap.max')):
    """Names of cgroup files whose live value differs from the budget (empty list = match)."""
    expected = expected_cgroup(b)
    return [f'{k}: live {values.get(k)!r}, budget {expected[k]!r}' for k in keys if values.get(k) != expected[k]]


def describe(b):
    return (f"memory cap {b['memory_max_bytes'] / GIB:g} GiB (admissible peak {b['admissible_peak_bytes'] / GIB:.2f} GiB), "
            f"swap {b['memory_swap_max_bytes'] / GIB:g} GiB, CPU quota {b['cpu_quota_percent']}%, "
            f"{b['nproc']} CPUs, sweep {','.join(map(str, b['worker_sweep']))}")


def shell_exports(b=None):
    """Lines for `eval` in scripts/run_portable.sh."""
    b = b or budget()
    return '\n'.join([f"SENTINEL_MEMORY_MAX_BYTES={b['memory_max_bytes']}",
                      f"SENTINEL_SWAP_MAX_BYTES={b['memory_swap_max_bytes']}",
                      f"SENTINEL_CPU_QUOTA={b['cpu_quota_percent']}",
                      f"SENTINEL_SWEEP='{' '.join(map(str, b['worker_sweep']))}'",
                      f"SENTINEL_BUDGET_TEXT='{describe(b)}'"])


if __name__ == '__main__':
    print(shell_exports())
