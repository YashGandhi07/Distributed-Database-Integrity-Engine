"""Performance comparison of Cassandra builds with cassandra-stress.

Every round starts a new single-node cluster per build, and the order of the builds alternates between rounds, so that
slow drifts of the machine (temperature, other programs) do not favour one build.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from . import report, sstable
from .cluster import Cluster, Node
from .experiments import COMPRESSION

PROFILE = """\
keyspace: bench
keyspace_definition: |
  CREATE KEYSPACE bench WITH replication = {{'class': 'SimpleStrategy', 'replication_factor': 1}};
table: data
table_definition: |
  CREATE TABLE data (k bigint PRIMARY KEY, v blob) WITH compression = {compression}
columnspec:
  - name: k
    population: seq(1..{rows})
  - name: v
    size: fixed({value_size})
insert:
  partitions: fixed(1)
queries:
  read:
    cql: select v from data where k = ?
    fields: samerow
"""
METRICS = {"Op rate": "ops_per_second", "Latency median": "p50_ms", "Latency 95th percentile": "p95_ms",
           "Latency 99th percentile": "p99_ms", "Total errors": "errors", "Total partitions": "partitions"}


def parse_stress(output: str) -> dict:
    """The totals of the summary which cassandra-stress prints at the end."""
    result = {}
    for line in output.splitlines():
        match = re.match(r"\s*([A-Za-z0-9 ]+?)\s*:\s*([\d,.]+)", line)
        if match and match[1] in METRICS:
            result[METRICS[match[1]]] = float(match[2].replace(",", ""))
    missing = set(METRICS.values()) - result.keys()
    if missing:
        raise RuntimeError(f"cassandra-stress did not report {sorted(missing)}:\n{output[-2000:]}")
    return result


def _java_pid(node: Node) -> int:
    # `cassandra -f` replaces the shell by java, so the process is the server itself
    return node.pid


class _RUsage(ctypes.Structure):  # struct rusage_info_v2 of macOS
    _fields_ = [("uuid", ctypes.c_uint8 * 16)] + [(n, ctypes.c_uint64) for n in (
        "user_time", "system_time", "pkg_idle_wkups", "interrupt_wkups", "pageins", "wired_size", "resident_size",
        "phys_footprint", "proc_start_abstime", "proc_exit_abstime", "child_user_time", "child_system_time",
        "child_pkg_idle_wkups", "child_interrupt_wkups", "child_pageins", "child_elapsed_abstime", "diskio_bytesread",
        "diskio_byteswritten")]


def usage(pid: int) -> dict:
    """CPU seconds, memory and physical disk I/O (reads served by the page cache are not included)."""
    ps = subprocess.run(["ps", "-o", "time=,rss=", "-p", str(pid)], capture_output=True, text=True, check=True).stdout.split()
    seconds = 0.0
    for part in ps[0].replace("-", ":").split(":"):
        seconds = seconds * 60 + float(part)
    result = {"cpu_s": seconds, "rss_mb": int(ps[1]) / 1024}
    if sys.platform == "darwin":
        info = _RUsage()
        if ctypes.CDLL(None).proc_pid_rusage(pid, 2, ctypes.byref(info)):
            raise OSError("proc_pid_rusage failed")
        result |= {"read_mb": info.diskio_bytesread / 2**20, "written_mb": info.diskio_byteswritten / 2**20}
    else:
        # ps on Linux shows whole seconds only
        result["cpu_s"] = sum(map(int, Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[11:13])) / os.sysconf("SC_CLK_TCK")
        io = dict(line.split(": ") for line in Path(f"/proc/{pid}/io").read_text().splitlines())
        result |= {"read_mb": int(io["read_bytes"]) / 2**20, "written_mb": int(io["write_bytes"]) / 2**20}
    return result


def evict(path: Path) -> None:
    """Drop the clean pages of a file from the page cache. Needs no privileges."""
    fd, size = os.open(path, os.O_RDONLY), path.stat().st_size
    try:
        if hasattr(os, "posix_fadvise"):
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
            return
        libc = ctypes.CDLL(None, use_errno=True)
        libc.mmap.restype = ctypes.c_void_p
        libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_longlong]
        address = libc.mmap(None, size, 1, 1, fd, 0)  # PROT_READ, MAP_SHARED
        if address == ctypes.c_void_p(-1).value:
            raise OSError(ctypes.get_errno(), "mmap failed")
        failed = libc.msync(ctypes.c_void_p(address), ctypes.c_size_t(size), 2)  # MS_INVALIDATE
        libc.munmap(ctypes.c_void_p(address), ctypes.c_size_t(size))
        if failed:
            raise OSError(ctypes.get_errno(), "msync failed")
    finally:
        os.close(fd)


@contextmanager
def _evicting(path: Path, interval_ms: int):
    """Keep a file mostly out of the page cache, like a file much larger than memory."""
    stop = threading.Event()

    def loop() -> None:
        while not stop.wait(interval_ms / 1000):
            evict(path)

    thread = threading.Thread(target=loop)
    if interval_ms:
        thread.start()
    try:
        yield
    finally:
        stop.set()
        if interval_ms:
            thread.join()


def _measured(node: Node, action) -> dict:
    before, started = usage(_java_pid(node)), time.monotonic()
    result = action() or {}
    seconds, after = time.monotonic() - started, usage(_java_pid(node))
    result |= {"seconds": seconds, "cpu_s": after["cpu_s"] - before["cpu_s"], "rss_mb": after["rss_mb"],
               "disk_read_mb": after["read_mb"] - before["read_mb"], "disk_written_mb": after["written_mb"] - before["written_mb"]}
    if "partitions" in result:
        result["cpu_us_per_op"] = result["cpu_s"] / result["partitions"] * 1e6
    return result


def _stress(source: Path, node: Node, profile: Path, *args: str) -> dict:
    env = dict(os.environ, CASSANDRA_HOME=str(source), JVM_OPTS="-Xmx1G")
    command = [str(source / "tools/bin/cassandra-stress"), "user", f"profile={profile}", *args,
               "-node", "127.0.0.1", "-port", f"native={node.native_port}"]
    run = subprocess.run(command, env=env, capture_output=True, text=True, timeout=1800)
    if run.returncode:
        raise RuntimeError(f"cassandra-stress failed: {(run.stdout + run.stderr)[:1500]}")
    return parse_stress(run.stdout)


def _only(files, seconds: float = 60) -> Path:
    """The one file left by a major compaction. Cassandra deletes the replaced files in the background, a moment after it reports success."""
    end = time.monotonic() + seconds
    while len(found := files()) != 1:
        if time.monotonic() > end:
            raise RuntimeError(f"expected one data file after the compaction, found {len(found)}")
        time.sleep(0.2)
    return found[0]


def run_once(source: Path, args: argparse.Namespace, compression: str) -> dict:
    root = Path(tempfile.mkdtemp(prefix="integritycore-bench-")) / "cluster"
    options = {"file_cache_enabled": str(args.chunk_cache).lower(), "disk_access_mode": args.disk_access_mode}
    cluster = Cluster(source, root, 1, heap="2G", options=options)
    try:
        with cluster:
            node = cluster[1]
            profile = root / "profile.yaml"
            profile.write_text(PROFILE.format(compression=COMPRESSION[compression], rows=args.rows, value_size=args.value_size))
            threads = f"threads={args.threads}"
            write = _measured(node, lambda: _stress(source, node, profile, "ops(insert=1)", f"n={args.rows}", "cl=ONE",
                                                    "no-warmup", "-rate", threads))
            node.nodetool("flush", "bench")
            compact = _measured(node, lambda: node.nodetool("compact", "bench", "data") and None)
            data = _only(lambda: node.data_files("bench", "data"))

            def read(seconds: int) -> dict:
                return _stress(source, node, profile, "ops(read=1)", f"duration={seconds}s", "cl=ONE", "no-warmup",
                               "-pop", f"dist=uniform(1..{args.rows})", "-rate", threads)

            read(args.warmup)
            with _evicting(data, args.evict_ms):
                reads = _measured(node, lambda: read(args.seconds))
            reads["disk_read_kb_per_op"] = reads["disk_read_mb"] * 1024 / reads["partitions"]
            return {"data_mb": data.stat().st_size / 2**20, "checksums_ok": sstable.verify(data).ok,
                    "write": write, "compact": compact, "read": reads}
    finally:
        cluster.delete()


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--build", action="append", required=True, metavar="LABEL=SOURCE", help="repeat for each build")
    parser.add_argument("--compression", nargs="+", choices=list(COMPRESSION), default=["off"])
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--rows", type=int, default=1_000_000)
    parser.add_argument("--value-size", type=int, default=500)
    parser.add_argument("--threads", type=int, default=16)
    parser.add_argument("--seconds", type=int, default=30, help="duration of the measured reads")
    parser.add_argument("--warmup", type=int, default=20)
    parser.add_argument("--evict-ms", type=int, default=0,
                        help="during the measured reads, drop the data file from the page cache this often (0: never)")
    parser.add_argument("--chunk-cache", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--disk-access-mode", default="mmap_index_only", choices=["mmap_index_only", "standard", "mmap"])
    parser.add_argument("--out", type=Path, default=Path("runs/bench.json"))


def main(args: argparse.Namespace) -> int:
    builds = [(label, Path(source).resolve()) for label, _, source in (b.partition("=") for b in args.build)]
    parameters = {k: v for k, v in vars(args).items() if k not in ("command", "build", "out")}
    rounds = []
    record = {"format": 1, "parameters": parameters, "builds": {label: report.environment(source) for label, source in builds}, "rounds": rounds}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    for number in range(args.rounds):
        for compression in args.compression:
            for label, source in (builds if number % 2 == 0 else builds[::-1]):
                load = os.getloadavg()[0]
                result = run_once(source, args, compression)
                rounds.append({"round": number + 1, "label": label, "compression": compression,
                               "load_before": round(load, 2), "result": result})
                args.out.write_text(json.dumps(record, indent=1))
                r = result["read"]
                print(f"round {number + 1} {compression} {label}: {r['ops_per_second']:.0f} reads/s, p99 {r['p99_ms']} ms", flush=True)
    print(report.benchmark(rounds))
    return 0
