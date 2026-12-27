# 3. Cassandra architecture

**Goal:** follow a write and a read through Cassandra.

All Cassandra nodes are equal; there is no master. A hash of the partition key (the *token*) decides which nodes store a
row. The node a client talks to is the *coordinator* of that request.

```mermaid
sequenceDiagram
  participant C as client
  participant N1 as node 1 (coordinator)
  participant N2 as node 2
  participant N3 as node 3
  C->>N1: INSERT k=1
  par
    N1->>N1: commit log + memtable
    N1->>N2: mutation
    N1->>N3: mutation
  end
  N2-->>N1: ack
  N1-->>C: ok (enough acks)
```

Inside a node:

| Part | Task | Class |
|---|---|---|
| Commit log | survives a crash | `CommitLog` |
| Memtable | newest data, in memory, sorted | `Memtable` |
| SSTable | immutable sorted file, written when the memtable is flushed | `SSTableReader`, `SortedTableWriter` |
| Compaction | merges SSTables | `CompactionTask` |
| Caches | the chunk cache holds pieces of files, off by default on trunk | `ChunkCache` |

**A read** merges the memtable with every SSTable that may contain the key. For each cell the highest timestamp wins.

**The important detail:** SSTables never change after they were written. So a checksum calculated at write time stays valid
for the life of the file. That is what makes the fix possible without a new file format.

## In this project

`Cluster` in `integritycore/cluster.py` writes a minimal `cassandra.yaml` for each node. All nodes use 127.0.0.1 with
different ports, so no administrator rights are needed.

## Questions

1. Why does Cassandra write to the commit log *and* the memtable?
2. An `UPDATE` cannot change an SSTable. What happens instead?
3. Why is immutability good for checksums?

## Exercise

Run `integritycore run compaction --source <tree> --seed 1 --keep`. Look at the files below `node1/data/ic/`. Which one do
you think holds the values? Check with `strings`.

<details><summary>Answers</summary>

1. The memtable makes reads fast but is lost in a crash; the commit log restores it.
2. A new version with a higher timestamp is written. Reads and compaction prefer it.
3. A changing file would need its checksum updated at the same instant, or the two could disagree after a crash.

Exercise: `...-Data.db`.
</details>
