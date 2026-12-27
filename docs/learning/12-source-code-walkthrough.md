# 12. Source code walkthrough

**Goal:** be able to open Cassandra and point at the bug and at the fix.

Paths are relative to `src/java/org/apache/cassandra/`. Read them in this order, with the source next to you.

## The read path

```mermaid
flowchart TB
  A[SinglePartitionReadCommand] --> B[SSTableReader / AbstractSSTableIterator]
  B --> C[RandomAccessReader<br/>one per read, moves through the file]
  C --> D[Rebufferer<br/>gives a buffer for a position]
  D --> E{FileHandle.Builder.complete<br/>chose this when the file was opened}
  E -- compressed --> F[CompressedChunkReader<br/>checks CRC]
  E -- uncompressed, before --> G[SimpleChunkReader or MmapRebufferer<br/>no check]
  E -- uncompressed, now --> H[ChecksummedChunkReader<br/>checks CRC]
```

**The bug is a choice, not a wrong calculation.** `FileHandle.Builder.complete` selects a reader. For uncompressed files it
selected one that has no checksums, although `CRC.db` lies next to the data.

## The patch, file by file

| File | Change | Why |
|---|---|---|
| `io/util/ChunkChecksums` (new) | loads `CRC.db` into off-heap memory, reference counted | needed for each chunk read, must not burden the garbage collector |
| `io/util/ChecksummedChunkReader` (new) | reads a whole chunk, checks it, then hands it out | the actual fix |
| `io/util/FileHandle` | carries the checksums and picks the reader | the choice described above |
| `io/sstable/format/SortedTableReaderLoadingBuilder` | `maybeLoadChecksums` when an existing SSTable is opened | common to both formats |
| `.../big/BigSSTableReaderLoadingBuilder`, `.../bti/BtiTableReaderLoadingBuilder` | call it | |
| `io/sstable/format/SortedTableWriter` | the same for SSTables that were just written | |
| `io/util/ChecksummedSequentialWriter` | CRC before data, rewind in `resetAndTruncate`, 16 KiB chunks | see below and [lesson 15](15-performance-benchmarking.md) |
| `io/util/RandomAccessReader` | forget a released buffer | double release |
| `io/sstable/AbstractSSTableIterator` | null check in the error handler | do not hide corruption |
| `io/util/ChecksumWriter`, `io/compress/CompressedSequentialWriter` (commit 3) | after data was removed, calculate the digest from the finished file | a running CRC cannot be rewound |
| `db/ColumnFamilyStore.withAllSSTables` (commit 4) | do not leave out suspect files when scrubbing | they are the ones to scrub |

## Three details worth defending

**1. Verify, then hand out.** In `readChunk` a failed check empties the buffer before throwing. Nobody can use bytes that
failed the check.

**2. No mmap for these files.** A memory-mapped page can be dropped by the kernel and read from disk again *after* we
checked it. So verified files are read into a private buffer even in `mmap` mode.

**3. The order in the writer.** Compaction opens the new file *early*, while it is still being written. A flush of data can
trigger that. If the CRC is appended after the data, a reader may see a chunk whose checksum does not exist yet: a false
alarm. So the CRC goes first. A superfluous CRC is harmless; a missing one is not.

## Questions

1. Why does `covers()` exist, and what happens if it returns false?
2. `CRC.db` is missing. What does the patch do, and is there an alternative?
3. Why is `crc_check_chance` a supplier and not a number?

## Exercise

Set a breakpoint, or add a log line, in `ChecksummedChunkReader.readChunk`. Run `SilentCorruptionTest` and look at the stack
trace. Match every frame with the diagram above.

<details><summary>Answers</summary>

1. The file may have more chunks than checksums, for example a truncated `CRC.db`. An unverifiable chunk counts as corrupt.
2. It warns and reads without checks. Refusing would make old or incomplete but good files unreadable. It is a deliberate
   choice for compatibility; the strict alternative is defensible.
3. `ALTER TABLE` can change it while files are open.
</details>
