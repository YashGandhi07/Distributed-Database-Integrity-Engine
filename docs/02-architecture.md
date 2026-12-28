# Architecture

IntegrityCore has two independent parts: a patch for Apache Cassandra, and a toolkit that judges any Cassandra build from
the outside. The toolkit shares no code with Cassandra.

As pictures: [test setup](assets/diagrams/cluster.png), [verification](assets/diagrams/verification.png), [spread of damage](assets/diagrams/propagation.png). They are drawn by `docs/assets/make.mjs`.

```mermaid
flowchart LR
  subgraph toolkit [integritycore, Python]
    CLI[cli] --> EXP[experiments]
    CLI --> BENCH[bench]
    EXP --> WL[workload<br/>correct value of every key]
    EXP --> CL[cluster<br/>real processes]
    EXP --> F[faults<br/>reversible damage]
    EXP --> S[sstable<br/>offline checksum check]
    EXP --> R[report<br/>JSON, Markdown]
    BENCH --> CL
    BENCH --> R
  end
  CL --> N1[(node 1)] & N2[(node 2)] & N3[(node 3)]
  F -- writes --> N1
  S -- reads --> N1 & N2 & N3
```

## The patch

```mermaid
sequenceDiagram
  participant Q as read or compaction
  participant R as RandomAccessReader
  participant C as ChecksummedChunkReader
  participant D as Data.db
  participant K as ChunkChecksums (CRC.db in memory)
  Q->>R: read at position p
  R->>C: chunk that contains p
  C->>D: read 64 KiB
  C->>K: CRC of chunk p / 64 KiB
  alt equal
    C-->>R: buffer
  else different
    C-->>Q: CorruptSSTableException
  end
```

### Alternatives

| | Protects existing files | Format change | Cost | Decision |
|---|---|---|---|---|
| **A. Verify with the existing `CRC.db`** | yes | no | reads whole 64 KiB chunks | **implemented**, first commit |
| **A2. The same with 16 KiB chunks for new files** | yes | no: the header states the size | less read amplification, four times as many checksums | **implemented**, second commit, because of the [measurements](04-performance.md) |
| B. Checksums inside `Data.db` | no | yes | smallest for reads | too large a change for this problem |
| C. Use `NoopCompressor` instead of "no compression" | only after rewriting | no | 16 KiB chunks | available today as a workaround |
| D. Compare more replicas on read | yes | no | several times the reads; fails with equal timestamps | does not solve it |

A is the smallest change that protects data which already exists. The checksums were always written, and never used.

### Decisions

- **`crc_check_chance` controls it**, as for compressed tables. A new option would need explaining; 0 restores the old
  behaviour. The default is 1, so protection is on.
- **Missing `CRC.db`: warn and read unverified.** Refusing would make good old files unreadable.
- **`CRC.db` which exists but is invalid: corrupt.** It cannot vouch for anything.
- **mmap mode uses normal reads for these files**, because the kernel may load a page again after it was checked.
- **Memory:** 4 bytes per chunk, off-heap. For 1 TB of uncompressed data 61 MB with 64 KiB chunks, 244 MB with 16 KiB.

## The toolkit

- Damage is only possible below a directory with the marker file of our clusters.
- All nodes use 127.0.0.1 and differ in ports, so neither administrator rights nor containers are needed.
- Every run stores seed, parameters, Cassandra commit and environment. `replay` repeats it.
- Exit status 0 / 1 / 2 (checks hold / violated / run failed) for use in CI.
- There is no dashboard. The Markdown and JSON reports were enough.
