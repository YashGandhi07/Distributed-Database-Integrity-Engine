"""Experiments on a cluster. Each returns plain data; what it means is decided in `verdict`."""

from __future__ import annotations

import random
import re
import shutil
import threading
import time
from collections import Counter
from pathlib import Path

from cassandra import ConsistencyLevel, ReadFailure, ReadTimeout

from . import faults, sstable
from .cluster import Cluster, NodeExited, Session
from .workload import Dataset

KEYSPACE, TABLE = "ic", "data"
COMPRESSION = {"off": "{'enabled': false}", "noop": "{'class': 'NoopCompressor'}", "lz4": "{'class': 'LZ4Compressor'}"}


def create_table(session: Session, compression: str, replicas: int, options: str = "") -> None:
    session.execute(f"CREATE KEYSPACE {KEYSPACE} WITH replication = "
                    f"{{'class': 'SimpleStrategy', 'replication_factor': {replicas}}}")
    # v is not text, because drivers drop the connection when they cannot decode the corrupt data they receive
    session.execute(f"CREATE TABLE {KEYSPACE}.{TABLE} (k int PRIMARY KEY, v blob) "
                    f"WITH compression = {COMPRESSION[compression]} {options}")


def _all(session: Session, statement, args: list[tuple], window: int = 200) -> list:
    """Run a statement for all arguments, a window at a time; a result is either rows or the exception."""
    results = []
    for start in range(0, len(args), window):
        for future in [session.run_async(statement, a) for a in args[start:start + window]]:
            try:
                results.append(future.result())
            except Exception as e:
                results.append(e)
    return results


def load(session: Session, data: Dataset, generation: int = 0) -> None:
    insert = session.prepare(f"INSERT INTO {KEYSPACE}.{TABLE} (k, v) VALUES (?, ?)", ConsistencyLevel.ALL)
    for result in _all(session, insert, [(k, data.value(k, generation).encode()) for k in range(data.keys)]):
        if isinstance(result, Exception):
            raise result


def read_all(session: Session, data: Dataset, cl: int, generation: int = 0) -> dict:
    """Read every key and compare with the only correct answer."""
    select = session.prepare(f"SELECT v FROM {KEYSPACE}.{TABLE} WHERE k = ?", cl)
    counts, errors = Counter(correct=0, wrong=0, missing=0, failed=0), Counter()
    for key, result in enumerate(_all(session, select, [(k,) for k in range(data.keys)])):
        if isinstance(result, Exception):
            counts["failed"] += 1
            errors[type(result).__name__] += 1
        else:
            row = result.one()
            counts["missing" if row is None else "correct" if row.v == data.value(key, generation).encode() else "wrong"] += 1
    return dict(counts) | {"errors": dict(errors)}


def inspect(cluster: Cluster, corrupt_values: list[str]) -> list[dict]:
    """What is on the disks: corrupt values per node, and whether checksums would still reveal them."""
    result = []
    for node in cluster.nodes:
        found = hidden = 0
        invalid = []
        for path in node.data_files(KEYSPACE, TABLE):
            report = sstable.verify(path)
            content = path.read_bytes()
            present = sum(v.encode() in content for v in corrupt_values)
            found += present
            if report.ok:
                hidden += present
            else:
                invalid.append(path.name)
        result.append({"node": node.index, "corrupt_values": found, "corrupt_values_with_valid_checksums": hidden,
                       "files_failing_checksums": invalid})
    return result


def _flush(cluster: Cluster) -> None:
    for node in cluster.nodes:
        node.nodetool("flush", KEYSPACE)


def _corrupt_values(cluster: Cluster, node: int, data: Dataset, rng: random.Random, count: int,
                    greater: bool) -> tuple[list[int], list[faults.Fault]]:
    """Corrupt `count` random values of a node. Values which are split by a chunk checksum are passed over."""
    victims, injected = [], []
    paths = cluster[node].data_files(KEYSPACE, TABLE)
    for key in rng.sample(range(data.keys), data.keys):
        if len(victims) == count:
            break
        found = [f for p in paths if (f := faults.replace_value(p, data.value(key).encode(), data.corrupt(key, greater).encode()))]
        if found:
            victims.append(key)
            injected += found
    if len(victims) != count:
        raise RuntimeError(f"found only {len(victims)} of {count} values on disk; a compressor changes them")
    return victims, injected


def propagation(cluster: Cluster, seed: int, compression: str = "off", keys: int = 2000, corruptions: int = 10,
                greater: bool = True, cl: str = "ALL") -> dict:
    """Corrupt values on one replica, read them through another node, then look at the disks of all replicas."""
    data, rng = Dataset(seed, keys), random.Random(seed)
    with cluster.connect(2) as session:
        create_table(session, compression, 3)
        load(session, data)
        _flush(cluster)
        victims, injected = _corrupt_values(cluster, 1, data, rng, corruptions, greater)
        reads = read_all(session, data, getattr(ConsistencyLevel, cl))
        time.sleep(1)  # read repair of a QUORUM read may still be sending
        _flush(cluster)
        return {"faults": [f.as_dict() for f in injected], "reads": reads,
                "disks": inspect(cluster, [data.corrupt(k, greater) for k in victims])}


def compaction(cluster: Cluster, seed: int, compression: str = "off", keys: int = 2000, corruptions: int = 10) -> dict:
    """Corrupt values, then compact: does the result carry them with valid checksums?"""
    data, rng = Dataset(seed, keys), random.Random(seed)
    with cluster.connect(1) as session:
        create_table(session, compression, 1)
        load(session, data)
        _flush(cluster)
        victims, injected = _corrupt_values(cluster, 1, data, rng, corruptions, True)
        bad = [data.corrupt(k, True) for k in victims]
        before = inspect(cluster, bad)
        compact = cluster[1].nodetool("compact", KEYSPACE, TABLE, check=False)
        return {"faults": [f.as_dict() for f in injected], "disks_before": before, "disks": inspect(cluster, bad),
                "compaction_reported_error": compact.returncode != 0}


def random_faults(cluster: Cluster, seed: int, compression: str = "off", keys: int = 3000, rounds: int = 40) -> dict:
    """Single node: inject one random fault at a time, read everything, undo the fault."""
    data, rng = Dataset(seed, keys), random.Random(seed)
    outcomes = []
    with cluster.connect(1) as session:
        create_table(session, compression, 1)
        load(session, data)
        _flush(cluster)
        (path,) = cluster[1].data_files(KEYSPACE, TABLE)
        clean = read_all(session, data, ConsistencyLevel.ONE)
        for i in range(rounds):
            kind = list(faults.RANDOM_FAULTS)[i % len(faults.RANDOM_FAULTS)]
            fault = faults.RANDOM_FAULTS[kind](path, rng)
            offline = sstable.verify(path)
            reads = read_all(session, data, ConsistencyLevel.ONE)
            fault.undo()
            outcomes.append({"kind": kind, "offset": fault.offset, "offline_detected": not offline.ok, "reads": reads})
        after = read_all(session, data, ConsistencyLevel.ONE)
    return {"reads_before_any_fault": clean, "rounds": outcomes, "reads_after_undo": after}


def recovery(cluster: Cluster, seed: int, compression: str = "off", keys: int = 1500, cycles: int = 5) -> dict:
    """Repeatedly corrupt a replica and repair it: drop what cannot be verified, then copy it from other replicas."""
    data, rng = Dataset(seed, keys), random.Random(seed)
    result = []
    with cluster.connect(1) as session:  # node 1 is never restarted
        create_table(session, compression, 3)
        load(session, data)
        _flush(cluster)
        for _ in range(cycles):
            node = cluster[rng.randint(2, 3)]
            path = rng.choice(node.data_files(KEYSPACE, TABLE))
            fault = faults.garbage_block(path, rng)
            damaged = read_all(session, data, ConsistencyLevel.ALL)
            started = time.monotonic()
            online = node.nodetool("scrub", "-s", KEYSPACE, TABLE, check=False)
            # `nodetool scrub` skips SSTables in which a read has found corruption, so stop the node and use sstablescrub
            still_bad = [f.name for f in node.data_files(KEYSPACE, TABLE) if not sstable.verify(f).ok]
            node.nodetool("drain")
            node.stop()
            scrub = node.tool("sstablescrub", "-s", KEYSPACE, TABLE)
            node.start()
            repair = node.nodetool("repair", "-full", KEYSPACE, TABLE, check=False)
            _flush(cluster)
            seconds = time.monotonic() - started
            recovered = read_all(session, data, ConsistencyLevel.ALL)
            result.append({"node": node.index, "fault_offset": fault.offset, "reads_while_damaged": damaged,
                           "online_scrub_ok": online.returncode == 0,
                           "failing_after_online_scrub": still_bad, "scrub_ok": scrub.returncode == 0, "repair_ok": repair.returncode == 0,
                           "seconds_to_recover": round(seconds, 1), "reads_after_recovery": recovered,
                           "files_failing_checksums": [f.name for n in cluster.nodes
                                                       for f in n.data_files(KEYSPACE, TABLE) if not sstable.verify(f).ok]})
    return {"cycles": result}


def streaming(cluster: Cluster, seed: int, compression: str = "off", keys: int = 2000, corruptions: int = 10) -> dict:
    """One replica holds corrupt values, another loses its disk and is filled again by streaming from the others."""
    data, rng = Dataset(seed, keys), random.Random(seed)
    with cluster.connect(1) as session:
        create_table(session, compression, 3)
        load(session, data)
        _flush(cluster)
        victims, injected = _corrupt_values(cluster, 2, data, rng, corruptions, True)
        lost = cluster[3]
        lost.nodetool("drain")
        lost.stop()
        for path in lost.data_files(KEYSPACE, TABLE):
            for component in path.parent.glob(path.name.removesuffix("Data.db") + "*"):
                component.unlink()
        shutil.rmtree(lost.root / "commitlog")
        lost.start()
        rebuild = lost.nodetool("repair", "-full", KEYSPACE, TABLE, check=False)
        _flush(cluster)
        return {"faults": [f.as_dict() for f in injected], "repair_ok": rebuild.returncode == 0,
                "files_on_the_new_disk": len(lost.data_files(KEYSPACE, TABLE)),
                "disks": inspect(cluster, [data.corrupt(k, True) for k in victims]),
                "reads": read_all(session, data, ConsistencyLevel.ALL)}


class _History:
    """For every key the last acknowledged and the last attempted generation. One writer per key."""

    def __init__(self, keys: int):
        self.acked, self.attempted = [0] * keys, [0] * keys


def clear_unfinished_transactions(schema: Path) -> int:
    """A process that dies while a table of system_schema is compacted leaves a log without COMMIT. Cassandra never cleans this keyspace up,
    and refuses to start once the replaced files are gone (contribution/related-bugs.md, 7). Delete the unfinished output and the log by hand."""
    found = 0
    for log in schema.glob("*/*_txn_*.log"):
        text = log.read_text()
        if "COMMIT:[" in text or "ABORT:[" in text:
            continue
        for prefix in re.findall(r"^ADD:\[(.+?),", text, re.M):
            for file in log.parent.glob(Path(prefix).name + "*"):
                file.unlink()
        log.unlink()
        found += 1
    return found


def chaos(cluster: Cluster, seed: int, compression: str = "off", keys: int = 5000, seconds: int = 60) -> dict:
    """Concurrent QUORUM reads and writes while one replica at a time is corrupted, crashed, paused or compacted.

    A read must return a generation between the last one acknowledged before it started and the last one attempted when
    it finished, with exactly the content written for it. The schedule of faults depends on the seed only; the
    interleaving with requests does not and differs between runs.
    """
    data, rng = Dataset(seed, keys), random.Random(seed)
    counts, wrong, events = Counter(), [], []
    history, lock, stop = _History(keys), threading.Lock(), threading.Event()

    def write(worker: int, workers: int) -> None:
        r = random.Random(f"{seed}/w{worker}")
        with cluster.connect(1) as session:
            insert = session.prepare(f"INSERT INTO {KEYSPACE}.{TABLE} (k, v) VALUES (?, ?)", ConsistencyLevel.QUORUM)
            while not stop.is_set():
                key = r.randrange(keys // workers) * workers + worker
                generation = history.attempted[key] + 1
                history.attempted[key] = generation
                try:
                    session.run(insert, (key, data.value(key, generation).encode()))
                    history.acked[key] = generation
                    outcome = "writes_ok"
                except Exception:
                    outcome = "writes_failed"
                with lock:
                    counts[outcome] += 1
                time.sleep(0.05)  # most keys must keep their value for long enough to be corrupted and read again

    def read(worker: int) -> None:
        r = random.Random(f"{seed}/r{worker}")
        with cluster.connect(1) as session:
            select = session.prepare(f"SELECT v FROM {KEYSPACE}.{TABLE} WHERE k = ?", ConsistencyLevel.QUORUM)
            while not stop.is_set():
                key = r.randrange(keys)
                low = history.acked[key]
                try:
                    row = session.run(select, (key,)).one()
                except Exception as e:
                    with lock:
                        counts["reads_failed_" + ("corruption_or_failure" if isinstance(e, ReadFailure) else
                                                  "timeout" if isinstance(e, ReadTimeout) else "other")] += 1
                    continue
                high = history.attempted[key]
                generation = next((g for g in range(high, -1, -1) if row and row.v == data.value(key, g).encode()), None)
                # stale: a value which was written but has been overwritten. A replica that lost data to scrub can cause
                # this until it is repaired.
                outcome = "reads_wrong" if generation is None else "reads_stale" if generation < low else "reads_correct"
                with lock:
                    counts[outcome] += 1
                    if outcome != "reads_correct" and len(wrong) < 20:
                        wrong.append({"key": key, "acked": low, "attempted": high, "value": row and row.v[:40].decode(errors="replace")})

    def start(node) -> str:
        """With disk_failure_policy 'stop' a node exits if it meets corruption while starting. Do what an operator would."""
        console = node.root / "console.log"
        before = console.stat().st_size
        try:
            node.start()
            return ""
        except NodeExited:
            with console.open("rb") as f:
                f.seek(before)
                reason = f.read().decode(errors="replace")  # of this start only
            if "inconsistent disk state for transaction" in reason and clear_unfinished_transactions(node.root / "data/system_schema"):
                return " (refused to start, unfinished system compaction; removed)" + start(node)
            if "CorruptSSTableException" not in reason:
                raise
            node.tool("sstablescrub", "-s", KEYSPACE, TABLE)
            node.start()
            node.nodetool("repair", "-full", KEYSPACE, TABLE, check=False)
            return " (refused to start with corrupt data; scrubbed, started and repaired)"

    def disturb() -> None:
        # node 1 coordinates all requests, so only the others are disturbed
        node = cluster[rng.choice([2, 3])]
        action = rng.choice(["corrupt", "corrupt", "corrupt", "crash", "pause", "restart", "compact"])
        if action == "corrupt":
            node.nodetool("flush", KEYSPACE, check=False)
            files = node.data_files(KEYSPACE, TABLE)
            if files:
                try:
                    path = rng.choice(files)
                    content = path.read_bytes()
                    # the first character after a random value's prefix: still valid text, only a checksum can tell
                    starts = [i for i in range(len(content) - 1) if content[i:i + 1] == b":" and content[i - 5:i - 4] == b"g"]
                    for offset in rng.sample(starts, min(5, len(starts))):
                        faults.replace(path, offset + 1, b"z", "value")
                except FileNotFoundError:
                    action = "corrupt (file was compacted away)"
        elif action == "crash":
            node.kill()
            action += start(node)
        elif action == "restart":
            node.stop()
            action += start(node)
        elif action == "pause":
            node.pause()
            time.sleep(4)
            node.resume()
        else:
            node.nodetool("compact", KEYSPACE, TABLE, check=False)
        events.append({"action": action, "node": node.index, "at": round(time.monotonic() - started, 1)})

    with cluster.connect(1) as session:
        create_table(session, compression, 3)
        load(session, data)
    _flush(cluster)
    threads = [threading.Thread(target=write, args=(i, 4)) for i in range(4)]
    threads += [threading.Thread(target=read, args=(i,)) for i in range(8)]
    started = time.monotonic()
    for t in threads:
        t.start()
    try:
        while time.monotonic() - started < seconds:
            disturb()
            time.sleep(1)
    finally:
        stop.set()
        for t in threads:
            t.join()
    return {"counts": dict(counts), "wrong_reads": wrong, "events": events}


def startup(cluster: Cluster, seed: int, compression: str = "off", keys: int = 1000) -> dict:
    """Does a node start with a damaged data file, or a damaged file of checksums (CRC.db, or CompressionInfo.db if the table is compressed)?"""
    data, node, cases = Dataset(seed, keys), cluster[1], []
    with cluster.connect() as session:
        create_table(session, compression, 1)
        load(session, data)
    _flush(cluster)
    node.nodetool("drain")
    node.stop()
    (path,) = node.data_files(KEYSPACE, TABLE)
    sums = path.with_name(path.name.replace("Data.db", "CRC.db" if compression == "off" else "CompressionInfo.db"))
    intact = {f: f.read_bytes() for f in path.parent.iterdir() if f.is_file()}
    faults.check_target(path)
    whole = intact[sums]
    damage = {"nothing": None, "a value in the data": (path, intact[path].replace(b":", b";", 1)), "checksums missing": (sums, None),
              "checksums empty": (sums, b""), "first bytes of the checksums": (sums, bytes(4 * [255]) + whole[4:]),
              "half of the checksums cut off": (sums, whole[:len(whole) // 2]), "last checksum": (sums, whole[:-1] + bytes([whole[-1] ^ 1]))}
    for name, change in damage.items():
        if change:
            change[0].unlink() if change[1] is None else change[0].write_bytes(change[1])
        before, started = (node.root / "console.log").stat().st_size, time.monotonic()
        case = {"damaged": name, "started": True}
        try:
            node.start()
            case["seconds"] = round(time.monotonic() - started, 1)
            with cluster.connect() as session:
                case["reads"] = read_all(session, data, ConsistencyLevel.ALL)
        except NodeExited:
            case["started"] = False
            if compression == "off":  # the way out, without giving up verification
                sstable.rebuild_checksums(path)
                node.start()
                with cluster.connect() as session:
                    case["reads_after_rebuild"] = read_all(session, data, ConsistencyLevel.ALL)
                case["verified_after_rebuild"] = sstable.verify(path).ok and sums.read_bytes() == whole  # as Cassandra wrote it, byte for byte
        with (node.root / "console.log").open("rb") as f:
            f.seek(before)
            case["errors"] = sorted(set(re.findall(r"\w+(?:Exception|Error)(?=:)", f.read().decode(errors="replace"))))
        node.kill()
        for f in path.parent.iterdir():
            if f.is_file():
                f.unlink()
        for f, content in intact.items():
            f.write_bytes(content)
        cases.append(case)
    return {"cases": cases}


def compatibility(old: Path, old_java: Path | None, source: Path, root: Path, seed: int, keys: int = 5000) -> dict:
    """Let a released version write an uncompressed table, import its files into `source`, read them, then damage them."""
    data = Dataset(seed, keys)
    imported = root / "import" / KEYSPACE / TABLE  # nodetool import requires this layout
    with Cluster(old, root / "old", 1, java_home=old_java) as cluster:
        with cluster.connect(1) as session:
            create_table(session, "off", 1)
            load(session, data)
        _flush(cluster)
        shutil.copytree(cluster[1].data_files(KEYSPACE, TABLE)[0].parent, imported)
    written = [f.name for f in sstable.data_files(imported)]
    offline = all(sstable.verify(f).ok for f in sstable.data_files(imported))
    with Cluster(source, root / "new", 1) as cluster:
        with cluster.connect(1) as session:
            create_table(session, "off", 1)
            cluster[1].nodetool("import", KEYSPACE, TABLE, str(imported))
            intact = read_all(session, data, ConsistencyLevel.ONE)
            _corrupt_values(cluster, 1, data, random.Random(seed), 5, True)
            damaged = read_all(session, data, ConsistencyLevel.ONE)
    return {"files": written, "offline_checksums_ok": offline, "reads_intact": intact, "reads_damaged": damaged}


EXPERIMENTS = {f.__name__.replace("_", "-"): f for f in (propagation, compaction, random_faults, recovery, streaming, chaos, startup)}
CLUSTER_SIZE = {"compaction": 1, "random-faults": 1, "startup": 1}


def _no_copies(r: dict, damaged_node: int) -> bool:
    return all(d["corrupt_values"] == 0 for d in r["disks"] if d["node"] != damaged_node)


def _complete(reads: dict) -> bool:
    return reads["wrong"] + reads["missing"] + reads["failed"] == 0


# The integrity properties each experiment checks. A failed read is acceptable, a wrong answer never is.
CHECKS = {
    "propagation": {
        "no wrong data returned": lambda r: r["reads"]["wrong"] == 0,
        "nothing lost": lambda r: r["reads"]["missing"] == 0,
        "healthy replicas not overwritten": lambda r: _no_copies(r, 1)},
    "streaming": {
        "no wrong data returned": lambda r: r["reads"]["wrong"] == 0,
        "other replicas not overwritten": lambda r: _no_copies(r, 2)},
    "compaction": {
        "corruption stays detectable": lambda r: all(d["corrupt_values_with_valid_checksums"] == 0 for d in r["disks"])},
    "random-faults": {
        "no wrong data returned": lambda r: all(o["reads"]["wrong"] == 0 for o in r["rounds"]),
        "nothing silently missing": lambda r: all(o["reads"]["missing"] == 0 for o in r["rounds"]),
        "no false alarm on intact data": lambda r: _complete(r["reads_before_any_fault"]) and _complete(r["reads_after_undo"])},
    "recovery": {
        "no wrong data returned": lambda r: all(c["reads_while_damaged"]["wrong"] == 0 for c in r["cycles"]),
        "all data back after recovery": lambda r: all(_complete(c["reads_after_recovery"]) for c in r["cycles"]),
        "all checksums valid after recovery": lambda r: all(not c["files_failing_checksums"] for c in r["cycles"])},
    "startup": {
        "an intact node starts": lambda r: r["cases"][0]["started"] and _complete(r["cases"][0]["reads"]),
        "no wrong data returned": lambda r: all(c["reads"]["wrong"] == 0 for c in r["cases"] if c["started"]),
        "rebuilt checksums bring everything back": lambda r: all(_complete(c["reads_after_rebuild"]) and c["verified_after_rebuild"]
                                                                 for c in r["cases"] if "reads_after_rebuild" in c)},
    "compatibility": {
        "old files are readable": lambda r: _complete(r["reads_intact"]),
        "no wrong data returned": lambda r: r["reads_damaged"]["wrong"] == 0},
    "chaos": {
        "no wrong data returned": lambda r: r["counts"].get("reads_wrong", 0) == 0,
        "requests were served": lambda r: r["counts"].get("reads_correct", 0) > 0 and r["counts"].get("writes_ok", 0) > 0,
        "damage was injected": lambda r: any(e["action"] == "corrupt" for e in r["events"])},
}


def verdict(name: str, result: dict) -> dict[str, bool]:
    return {what: check(result) for what, check in CHECKS[name].items()}


def new_cluster(name: str, source: Path, root: Path, port_offset: int = 0) -> Cluster:
    return Cluster(source, root, CLUSTER_SIZE.get(name, 3), port_offset=port_offset)
