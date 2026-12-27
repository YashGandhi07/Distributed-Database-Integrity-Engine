"""Run records: everything needed to understand and repeat an experiment."""

from __future__ import annotations

import json
import platform
import statistics
import subprocess
from datetime import datetime, timezone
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
    return {"format": 1, "experiment": name, "label": label, "parameters": params, "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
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


def _summary(run: dict) -> str:
    r, name = run["result"], run["experiment"]
    if name == "cloud":
        return ", ".join(f"{sum(c['outcome'] == o for c in r['copies'])} {o}" for o in ("correct", "wrong", "missing", "pending"))
    if name == "propagation":
        reads = r["reads"]
        disks = ", ".join(str(d["corrupt_values"]) for d in r["disks"])
        return f"{len(r['faults'])} corrupted; reads: {reads['correct']} correct, {reads['wrong']} wrong, {reads['failed']} failed; corrupt values on nodes 1, 2, 3: {disks}"
    if name == "streaming":
        reads, new = r["reads"], r["disks"][2]
        return (f"{len(r['faults'])} corrupted on node 2; repair of the empty node 3 {'succeeded' if r['repair_ok'] else 'reported an error'}; "
                f"corrupt values there: {new['corrupt_values']}; reads: {reads['correct']} correct, {reads['wrong']} wrong, {reads['failed']} failed")
    if name == "compaction":
        d = r["disks"][0]
        return f"{len(r['faults'])} corrupted; {d['corrupt_values_with_valid_checksums']} hidden behind valid checksums afterwards"
    if name == "random-faults":
        rounds = r["rounds"]
        silent = sum(o["reads"]["wrong"] + o["reads"]["missing"] > 0 for o in rounds)
        failed = sum(o["reads"]["failed"] > 0 and o["reads"]["wrong"] + o["reads"]["missing"] == 0 for o in rounds)
        return f"{len(rounds)} faults; {silent} gave wrong or missing data, {failed} only failed reads, {len(rounds) - silent - failed} no effect"
    if name == "recovery":
        c = r["cycles"]
        return f"{len(c)} cycles; seconds to recover: {', '.join(str(x['seconds_to_recover']) for x in c)}"
    if name == "compatibility":
        a, b = r["reads_intact"], r["reads_damaged"]
        return (f"{', '.join(r['files'])}; intact: {a['correct']} correct, {a['wrong'] + a['missing'] + a['failed']} not; "
                f"5 values damaged: {b['wrong']} wrong, {b['failed']} failed")
    counts = r["counts"]
    failed = sum(v for k, v in counts.items() if k.startswith("reads_failed"))
    return f"{counts.get('reads_correct', 0)} correct, {counts.get('reads_wrong', 0)} wrong, {counts.get('reads_stale', 0)} stale, {failed} failed reads; {counts.get('writes_ok', 0)} writes; {len(r['events'])} disturbances"


def markdown(runs: list[dict]) -> str:
    lines = ["| Build | Experiment | Parameters | Result | Checks |", "|---|---|---|---|---|"]
    for run in sorted(runs, key=lambda r: (r["experiment"], str(r["parameters"]), r["label"])):
        params = ", ".join(f"{k}={v}" for k, v in run["parameters"].items())
        failed = [k for k, ok in run["checks"].items() if not ok]
        lines.append(f"| {run['label']} | {run['experiment']} | {params} | {_summary(run)} | "
                     f"{'pass' if not failed else 'VIOLATED: ' + '; '.join(failed)} |")
    return "\n".join(lines) + "\n"


METRIC_ORDER = ["ops_per_second", "p50_ms", "p95_ms", "p99_ms", "cpu_us_per_op", "disk_read_mb", "disk_written_mb", "rss_mb"]


def benchmark(rounds: list[dict]) -> str:
    """Medians with the range over all rounds, and the ratio of the medians to the first build."""
    lines = ["| Table | Phase | Metric | " + " | ".join(dict.fromkeys(r["label"] for r in rounds)) + " | Ratio |"]
    labels = list(dict.fromkeys(r["label"] for r in rounds))
    lines.append("|" + "---|" * (4 + len(labels)))
    for compression in dict.fromkeys(r["compression"] for r in rounds):
        for phase in ("write", "compact", "read"):
            metrics = {"compact": ["seconds", "cpu_s"], "read": METRIC_ORDER + ["disk_read_kb_per_op"]}.get(phase, METRIC_ORDER)
            for metric in metrics:
                samples = {label: [r["result"][phase][metric] for r in rounds if metric in r["result"][phase]
                                   and r["label"] == label and r["compression"] == compression] for label in labels}
                if not all(samples.values()):
                    continue
                medians = [statistics.median(v) for v in samples.values()]
                cells = [f"{m:.4g} ({min(v):.4g}–{max(v):.4g})" for m, v in zip(medians, samples.values())]
                ratios = ", ".join(f"{m / medians[0]:.2f}" if medians[0] else "–" for m in medians[1:])
                lines.append(f"| {compression} | {phase} | {metric} | {' | '.join(cells)} | {ratios} |")
    return "\n".join(lines) + "\n"
