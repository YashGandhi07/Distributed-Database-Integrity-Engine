# CASSANDRA-12682: Verify checksums when reading uncompressed SSTables

### Problem

Uncompressed SSTables have a CRC32 per 64 KiB chunk in `CRC.db`, but reads and compaction do not look at it. If a value is
damaged on disk, it is returned without an error. If it is greater than the correct value, read repair writes it to the healthy
replicas, as the timestamps are equal. Compaction gives it a new valid checksum. Compressed tables, the default, are not affected.

### Change

**Commit 1** verifies each chunk of an uncompressed data file when it is read, with probability `crc_check_chance`, as for
compressed files. There is no new option and no change of the file format. While testing this, three problems had to be fixed:

- `ChecksummedSequentialWriter` wrote the checksum after the data, although flushing data can open the file early, and
  `resetAndTruncate` did not rewind `CRC.db`.
- `RandomAccessReader` kept a released buffer if reading the next one failed, and released it again on close. With the chunk cache
  this frees a chunk still in use, and later reads never return. **Compressed tables are affected, too.**
- `AbstractSSTableIterator` replaced the corruption error of a first chunk by a `NullPointerException`.

**Commit 2** writes a checksum per 16 KiB for new files, which reduces the cost of small reads. The size is in the header of
`CRC.db`, which all readers use already. It is separate, so that it can be discussed separately.

**Commit 3** writes the right `Digest.crc32` after a rewind. Until now the running CRC kept the data that scrub had removed again, for
compressed files as well, and `nodetool verify -e` called the intact result corrupt.

**Commit 4** lets `nodetool scrub` process SSTables that are marked suspect. It skipped them, the only ones that need it, and
reported success. Commits 3 and 4 do not depend on 1 and 2 and may be better as their own issues.

### Tests

New: `SilentCorruptionTest` (`big` and `bti`; 13 of 16 fail without the patch), `CorruptionPropagationTest` (3 nodes, also during a
network partition), `ChecksummedChunkReaderTest`. `CompressedSequentialWriterTest` now checks the digest. Four existing classes damage uncompressed files to test the *parser*; they now set
`crc_check_chance = 0` for this.

The source changes also apply to `cassandra-6.0`, where the new tests and the cluster experiments pass on x86-64, too.

397 test classes around storage, compaction, streaming, repair and tools (3,843 tests) pass on Linux, JDK 17. **Not run: the complete CI.**

### Cost

500-byte random reads, single node, median of 5 rounds, Apple M5, macOS:

| | trunk | commit 1 | both |
|---|---|---|---|
| CPU per read, cached | 70 µs | 86 µs (+23%) | 75 µs (+8%) |
| read from disk per operation, uncached | 16 KB | 57 KB | 16 KB |

On Linux (arm64, 4 KiB pages): 9.7 KB per operation on trunk, 17.3 KB with the patch, and 21.8 KB for `NoopCompressor` on trunk; CPU
per read uncached 79.4, 86.0 and 88.4 µs. Writes and compaction: no measurable difference. Off-heap memory: 4 bytes per chunk, 244 MB per TB with 16 KiB chunks.

### Behaviour to discuss

1. **On by default after an upgrade?** Damage that was silent becomes `CorruptSSTableException`.
2. Scrub now drops all partitions of a corrupt chunk instead of salvaging what it can parse.
3. Files whose `CRC.db` was written wrongly by scrub in earlier versions are intact but rejected. `NEWS.txt` explains the way out.
4. A missing `CRC.db` leads to a warning and unverified reads. One whose header can't be read stops the node at startup, like a damaged `CompressionInfo.db`.
   Until now nothing opened the file then, and `sstablescrub` can't open such an SSTable either. Alternatives: a warning and unverified reads, or
   rebuilding `CRC.db` if `Digest.crc32` matches.
5. `nodetool scrub` now touches files it used to leave alone.

### Credits and disclosure

The behaviour was described in CASSANDRA-10154 and CASSANDRA-12682 and by Ganesan et al., *Redundancy Does Not Imply Fault
Tolerance*, FAST 2017. Code, tests and this text were written with an AI assistant (Claude Opus 5.6); see `Assisted-by` in the
commits.
