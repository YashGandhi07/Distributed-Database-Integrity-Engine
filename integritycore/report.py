"""Run records: everything needed to understand and repeat an experiment."""

from __future__ import annotations

import json
import platform
import statistics
import subprocess
from datetime import datetime, UTC
from pathlib import Path


def _git(source: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(source), *args], capture_output=True, text=True).stdout.strip()


def environment(source: Path) -> dict:
    if not (source / "build.xml").exists():       # not a Cassandra tree: the experiment ran against something else
        return {"platform": platform.platform(), "machine": platform.machine(), "python": platform.python_version()}
    java = subprocess.run(["java", "-version"], capture_output=True, text=True).stderr.splitlines()
    return {"cassandra_commit": _git(source, "rev-parse", "HEAD"), "cassandra_branch": _git(source, "branch", "--show-current"),
            "uncommitted_source_changes": bool(_git(source, "status", "--porcelain", "--", "src")),
            "platform": platform.platform(), "machine": platform.machine(), "python": platform.python_version(),
            "java": java[0] if java else None}


def record(name: str, params: dict, source: Path, label: str, result: dict, checks: dict, seconds: float) -> dict:
    return {"format": 1, "experiment": name, "label": label, "parameters": params, "time": datetime.now(UTC).isoformat(timespec="seconds"),
            "seconds": round(seconds, 1), "environment": environment(source), "checks": checks, "result": result}


def save(run: dict, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    base = f"{run['label']}-{run['experiment']}-{run['parameters'].get('compression', '')}-{run['parameters'].get('seed', '')}"
    path, n = directory / f"{base}.json", 1
    while path.exists():
        n += 1
        path = directory / f"{base}-{n}.json"
    path.write_text(json.dumps(run, indent=1))
    return path


def _reads(r: dict) -> str:
    return f"{r['correct']} correct, {r['wrong']} wrong, {r['failed']} failed"


def _cloud(r: dict) -> str:
    return ", ".join(f"{sum(c['outcome'] == o for c in r['copies'])} {o}" for o in ("correct", "wrong", "missing", "pending"))


def _propagation(r: dict) -> str:
    disks = ", ".join(str(d["corrupt_values"]) for d in r["disks"])
    return f"{len(r['faults'])} corrupted; reads: {_reads(r['reads'])}; corrupt values on nodes 1, 2, 3: {disks}"


def _streaming(r: dict) -> str:
    return (f"{len(r['faults'])} corrupted on node 2; repair of the empty node 3 {'succeeded' if r['repair_ok'] else 'reported an error'}; "
            f"corrupt values there: {r['disks'][2]['corrupt_values']}; reads: {_reads(r['reads'])}")


def _compaction(r: dict) -> str:
    return f"{len(r['faults'])} corrupted; {r['disks'][0]['corrupt_values_with_valid_checksums']} hidden behind valid checksums afterwards"


def _random_faults(r: dict) -> str:
    rounds = r["rounds"]
    silent = sum(o["reads"]["wrong"] + o["reads"]["missing"] > 0 for o in rounds)
    failed = sum(o["reads"]["failed"] > 0 and o["reads"]["wrong"] + o["reads"]["missing"] == 0 for o in rounds)
    return f"{len(rounds)} faults; {silent} gave wrong or missing data, {failed} only failed reads, {len(rounds) - silent - failed} no effect"


def _recovery(r: dict) -> str:
    return f"{len(r['cycles'])} cycles; seconds to recover: {', '.join(str(c['seconds_to_recover']) for c in r['cycles'])}"


def _compatibility(r: dict) -> str:
    a, b = r["reads_intact"], r["reads_damaged"]
    return (f"{', '.join(r['files'])}; intact: {a['correct']} correct, {a['wrong'] + a['missing'] + a['failed']} not; "
            f"5 values damaged: {b['wrong']} wrong, {b['failed']} failed")


def _chaos(r: dict) -> str:
    n = {k: r["counts"].get(k, 0) for k in ("reads_correct", "reads_wrong", "reads_stale", "writes_ok")}
    failed = sum(v for k, v in r["counts"].items() if k.startswith("reads_failed"))
    return (f"{n['reads_correct']} correct, {n['reads_wrong']} wrong, {n['reads_stale']} stale, {failed} failed reads; "
            f"{n['writes_ok']} writes; {len(r['events'])} disturbances")


def _startup(r: dict) -> str:
    return "; ".join(f"{c['damaged']}: " + (f"starts, {c['reads']['correct']} correct, {c['reads']['wrong']} wrong, {c['reads']['missing']} missing, "
                                             f"{c['reads']['failed']} failed" if c["started"] else "refuses to start"
                                             + (f", {c['reads_after_rebuild']['correct']} correct after rebuilding"
                                                if "reads_after_rebuild" in c else "")) for c in r["cases"])


SUMMARIES = {"cloud": _cloud, "propagation": _propagation, "streaming": _streaming, "compaction": _compaction, "random-faults": _random_faults,
             "recovery": _recovery, "compatibility": _compatibility, "chaos": _chaos, "startup": _startup}


def markdown(runs: list[dict]) -> str:
    lines = ["| Build | Experiment | Parameters | Result | Checks |", "|---|---|---|---|---|"]
    for run in sorted(runs, key=lambda r: (r["experiment"], str(r["parameters"]), r["label"])):
        params = ", ".join(f"{k}={v}" for k, v in run["parameters"].items())
        failed = [k for k, ok in run["checks"].items() if not ok]
        lines.append(f"| {run['label']} | {run['experiment']} | {params} | {SUMMARIES[run['experiment']](run['result'])} | "
                     f"{'pass' if not failed else 'VIOLATED: ' + '; '.join(failed)} |")
    return "\n".join(lines) + "\n"


METRIC_ORDER = ["ops_per_second", "p50_ms", "p95_ms", "p99_ms", "cpu_us_per_op", "disk_read_mb", "disk_written_mb", "rss_mb"]


def benchmark(rounds: list[dict]) -> str:
    """Medians with the range over all rounds, and the ratio of the medians to the first build."""
    labels = list(dict.fromkeys(r["label"] for r in rounds))
    lines = [f"| Table | Phase | Metric | {' | '.join(labels)} | Ratio |", "|" + "---|" * (4 + len(labels))]
    phases = {"write": METRIC_ORDER, "compact": ["seconds", "cpu_s"], "read": [*METRIC_ORDER, "disk_read_kb_per_op"]}
    for compression in dict.fromkeys(r["compression"] for r in rounds):
        for phase, metrics in phases.items():
            for metric in metrics:
                samples = [[r["result"][phase][metric] for r in rounds
                            if (r["label"], r["compression"]) == (label, compression) and metric in r["result"][phase]] for label in labels]
                if all(samples):
                    lines.append(f"| {compression} | {phase} | {metric} | {_compared(samples)} |")
    return "\n".join(lines) + "\n"


def _compared(samples: list[list[float]]) -> str:
    medians = [statistics.median(v) for v in samples]
    cells = [f"{m:.4g} ({min(v):.4g}–{max(v):.4g})" for m, v in zip(medians, samples, strict=True)]
    ratios = ", ".join(f"{m / medians[0]:.2f}" if medians[0] else "–" for m in medians[1:])
    return " | ".join([*cells, ratios])
