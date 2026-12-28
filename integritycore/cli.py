"""Command line. Exit status: 0 all integrity checks hold, 1 at least one is violated, 2 the run itself failed."""

from __future__ import annotations

import argparse
import inspect
import json
import os
import random
import shutil
import sys
import tempfile
import time
from pathlib import Path

from . import cloud, report, sstable

try:
    from . import bench, experiments
except ModuleNotFoundError as e:  # checking files and servers needs no Cassandra driver; running clusters does
    if e.name != "cassandra":
        raise
    bench = experiments = None


def _parameters(function) -> dict:
    return {k: p.default for k, p in inspect.signature(function).parameters.items() if k not in ("cluster", "seed")}


def run_experiment(name: str, source: Path, label: str, params: dict, out: Path, port_offset: int = 0,
                   keep: bool = False) -> dict:
    root = Path(tempfile.mkdtemp(prefix="integritycore-")) / "cluster"
    cluster = experiments.new_cluster(name, source, root, port_offset)
    started = time.monotonic()
    with cluster:
        result = experiments.EXPERIMENTS[name](cluster, **params)
    run = report.record(name, params, source, label, result, experiments.verdict(name, result), time.monotonic() - started)
    path = report.save(run, out)
    if keep:
        print(f"cluster files: {root}")
    else:
        cluster.delete()
    print(report.markdown([run]) + f"\nsaved {path}")
    return run


def _add_cluster_commands(commands) -> None:
    run = commands.add_parser("run", help="run an experiment on a new local cluster")
    names = run.add_subparsers(dest="experiment", required=True)
    for name, function in experiments.EXPERIMENTS.items():
        p = names.add_parser(name, help=(function.__doc__ or "").splitlines()[0])
        p.add_argument("--source", type=Path, required=True, help="built Cassandra source tree")
        p.add_argument("--label", default="run", help="name of the build in reports")
        p.add_argument("--out", type=Path, default=Path("runs"))
        p.add_argument("--port-offset", type=int, default=0, help="run clusters side by side with e.g. 0 and 10")
        p.add_argument("--keep", action="store_true", help="keep the files of the cluster")
        p.add_argument("--seed", type=int, help="default: random")
        for key, default in _parameters(function).items():
            if isinstance(default, bool):
                p.add_argument(f"--{key}", action=argparse.BooleanOptionalAction, default=default)
            else:
                p.add_argument(f"--{key}", type=type(default), default=default,
                               choices=list(experiments.COMPRESSION) if key == "compression" else None)

    replay = commands.add_parser("replay", help="repeat a recorded run with the same seed and parameters")
    replay.add_argument("record", type=Path)
    replay.add_argument("--source", type=Path, required=True)
    replay.add_argument("--port-offset", type=int, default=0)
    replay.add_argument("--label", default="replay")
    replay.add_argument("--out", type=Path, default=Path("runs"))

    compat = commands.add_parser("compatibility", help="read uncompressed files written by a released version")
    compat.add_argument("--old", type=Path, required=True, help="unpacked binary release")
    compat.add_argument("--old-java", type=Path, help="JAVA_HOME for the old version")
    compat.add_argument("--source", type=Path, required=True)
    compat.add_argument("--label", default="run")
    compat.add_argument("--seed", type=int, default=1)
    compat.add_argument("--out", type=Path, default=Path("runs"))

    bench.add_arguments(commands.add_parser("bench", help="compare read and write performance of builds"))


# Each command returns whether all checks hold.

def _run(args) -> bool:
    seed = args.seed if args.seed is not None else random.SystemRandom().randrange(2**31)
    params = {"seed": seed} | {k: getattr(args, k) for k in _parameters(experiments.EXPERIMENTS[args.experiment])}
    run = run_experiment(args.experiment, args.source, args.label, params, args.out, args.port_offset, args.keep)
    return all(run["checks"].values())


def _replay(args) -> bool:
    old = json.loads(args.record.read_text())
    new = run_experiment(old["experiment"], args.source, args.label, old["parameters"], args.out, args.port_offset)
    print("same checks as recorded" if new["checks"] == old["checks"] else "checks differ from the record")
    return all(new["checks"].values())


def _compatibility(args) -> bool:
    root, started = Path(tempfile.mkdtemp(prefix="integritycore-")), time.monotonic()
    result = experiments.compatibility(args.old, args.old_java, args.source, root, args.seed)
    checks = experiments.verdict("compatibility", result)
    run = report.record("compatibility", {"seed": args.seed, "old": args.old.name}, args.source, args.label, result,
                        checks, time.monotonic() - started)
    print(report.markdown([run]) + f"\nsaved {report.save(run, args.out)}")
    shutil.rmtree(root)
    return all(checks.values())


def _verify(args) -> bool:
    files = [f for p in args.paths for f in (sorted(p.rglob("*-Data.db")) if p.is_dir() else [p])]
    bad = [r for r in map(sstable.verify, files) if not r.ok]
    for r in bad:
        print(f"CORRUPT {r.data_file}: chunks at {r.bad_chunks[:10]}, digest ok: {r.digest_ok}, error: {r.error}")
    print(f"{len(files)} SSTables, {len(bad)} corrupt")
    return not bad


def _rebuild_checksums(args) -> bool:
    for path in args.files:
        try:
            sstable.rebuild_checksums(path)
        except ValueError as e:
            print(f"refused {path}: {e}", file=sys.stderr)
            return False
        print(f"rebuilt the checksums of {path}")
    return True


def _cloud(args) -> bool:
    server, started = cloud.Cloud(args.url, os.environ.get("INTEGRITYCORE_CLOUD_TOKEN", "")), time.monotonic()
    result = cloud.verify(server, args.ledger, wait=args.wait, backup_hours=args.backup_hours)
    checks = cloud.verdict(result)
    run = report.record("cloud", {}, Path("."), "personal-cloud", result, checks, time.monotonic() - started)
    print(f"{report.markdown([run])}\nsaved {report.save(run, args.out)}")
    if args.publish is not None:
        sent = [cloud.publish(server, r) for r in [run, *(json.loads(p.read_text()) for p in args.publish)] if "checks" in r]
        print(f"published {sum(sent)} new of {len(sent)} records")
    return all(checks.values())


def _report(args) -> bool:
    records = [json.loads(p.read_text()) for p in args.records]
    print(report.markdown([r for r in records if "experiment" in r]))
    for r in (r for r in records if "rounds" in r):  # benchmarks
        print(f"{r['parameters']}\n\n{report.benchmark(r['rounds'])}")
    return True


def _bench(args) -> bool:
    return bench.main(args) == 0


COMMANDS = {"run": _run, "replay": _replay, "compatibility": _compatibility, "verify": _verify, "rebuild-checksums": _rebuild_checksums,
            "cloud": _cloud, "report": _report, "bench": _bench}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="integritycore", description=__doc__,
                                     epilog=None if experiments else "Install integritycore[cluster] for run, replay, compatibility and bench.")
    commands = parser.add_subparsers(dest="command", required=True)

    if experiments:
        _add_cluster_commands(commands)

    verify = commands.add_parser("verify", help="check the checksums of SSTables without Cassandra (read-only)")
    verify.add_argument("paths", type=Path, nargs="+", help="Data.db files or directories")

    summary = commands.add_parser("report", help="summarise recorded runs as Markdown")
    summary.add_argument("records", type=Path, nargs="+")

    rebuild = commands.add_parser("rebuild-checksums", help="write a damaged CRC.db again, if Digest.crc32 proves the data intact; stop the node first")
    rebuild.add_argument("files", type=Path, nargs="+", help="Data.db files")
    remote = commands.add_parser("cloud", help="verify a PersonalCloud server from outside; token in INTEGRITYCORE_CLOUD_TOKEN")
    remote.add_argument("url")
    remote.add_argument("--ledger", type=Path, default=Path.home() / ".integritycore" / "cloud-ledger.json", help="this program's own record of what it wrote")
    remote.add_argument("--wait", type=float, default=60, help="seconds to wait until a backup made after this start has been restored")
    remote.add_argument("--backup-hours", type=float, default=0, help="data younger than this may be missing from restored backups, for scheduled checks")
    remote.add_argument("--out", type=Path, default=Path("runs"))
    remote.add_argument("--publish", type=Path, nargs="*", metavar="RECORD", help="also send the result, and any recorded runs, to the server's portal")

    args = parser.parse_args(argv)
    try:
        return 0 if COMMANDS[args.command](args) else 1
    except (RuntimeError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
