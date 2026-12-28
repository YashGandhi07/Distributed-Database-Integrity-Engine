"""What a process leaves that dies while it compacts system_schema: start, compact, start again (related-bugs.md, 7).

python contribution/reproduce-startup.py upstream/cassandra"""
import shutil
import sys
import tempfile
import uuid
import zlib
from pathlib import Path

from integritycore.cluster import Cluster, NodeExited


def record(kind: str, prefix: str, updated: int, files: int) -> str:
    """One line of a transaction log, with the checksum of LogRecord.computeChecksum."""
    crc = zlib.crc32(kind.encode(), zlib.crc32(prefix.encode()))
    for part in (updated & 0xFFFFFFFF, updated >> 32, files):
        crc = zlib.crc32(part.to_bytes(4, "big"), crc)
    return f"{kind}:[{prefix},{updated},{files}][{crc}]\n"


root = Path(tempfile.mkdtemp(prefix="integritycore-")).resolve() / "cluster"
cluster = Cluster(Path(sys.argv[1]), root, 1)
refused = False
with cluster:
    node = cluster[1]
    with cluster.connect(1) as session:
        for i in range(2):
            session.execute(f"create keyspace k{i} with replication = {{'class': 'SimpleStrategy', 'replication_factor': 1}}")
            node.nodetool("flush", "system_schema")
    node.nodetool("drain")
    node.stop()

    # The state in the middle of a compaction: the new file is there, the old one not yet deleted, and the log has no COMMIT.
    table = next(p for p in (node.root / "data/system_schema").iterdir() if p.name.startswith("keyspaces-"))
    old = sorted(table.glob("*-Data.db"))[0].name.removesuffix("Data.db")
    version = old.split("-")[0]
    new = f"{version}-99999-big-"
    files = list(table.glob(old + "*"))
    for f in files:
        shutil.copy2(f, table / f.name.replace(old, new))
    updated = max(int(f.stat().st_mtime * 1000) for f in files if "Statistics" not in f.name)
    log = table / f"{version}_txn_compaction_{uuid.uuid1()}.log"
    log.write_text(record("ADD", f"{table}/{new}", 0, 0) + record("REMOVE", f"{table}/{old}", updated, len(files)))

    for step in ("first start", "start after a compaction"):
        try:
            node.start()
        except NodeExited:
            refused = True
            print(f"{step}: refused, inconsistent disk state: {'inconsistent disk state' in (node.root / 'console.log').read_text()}")
            break
        print(f"{step}: starts, unfinished logs left: {len(list(table.glob('*_txn_*')))}")
        node.nodetool("compact", "system_schema", check=False)
        node.nodetool("drain")
        node.stop()
cluster.delete()
sys.exit(refused)
