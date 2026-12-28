# Project handoff

State: 2026-12-28. For whoever continues, including the author in six months. The repository is private on GitHub. Nothing has been
submitted to Apache. What was verified, and how: [the audit](FINAL_ENGINEERING_AUDIT.md). For an outside reviewer: [REVIEW.md](REVIEW.md).

## What exists

| Part | Where | State |
|---|---|---|
| Patch, 4 commits | `contribution/*.patch`; branch `CASSANDRA-12682-16k/trunk` in `upstream/cassandra-patched16` | complete, own tests pass |
| Patch, first commit only | branch `CASSANDRA-12682/trunk` in `upstream/cassandra-patched` | complete, used for comparison |
| Unmodified Cassandra | `upstream/cassandra`, trunk `c2432d3e5ce6`, plus our untracked tests | reference |
| Toolkit | `integritycore/`, `tests/` | complete, 40 tests |
| Evidence | `evidence/*/*.json` | committed; `python evidence/totals.py` adds it up |
| Lessons | `docs/learning/` | 20 |

`upstream/` and `.tools/` are not in git: they are large and can be created again (README, setup).

## Continue working

```sh
source env.sh                               # Java, Ant and local caches for this shell
cd upstream/cassandra-patched16 && icant jar
icant testsome -Dtest.name=org.apache.cassandra.io.sstable.SilentCorruptionTest
```

## Architecture decisions

Reasons and alternatives are in [architecture](02-architecture.md) and [trade-offs](learning/16-engineering-trade-offs.md).

1. Use the existing `CRC.db`; no new format.
2. Reuse `crc_check_chance`; no new option.
3. Check in a `ChunkReader`, so that reads, compaction, scrub and repair are all covered.
4. 16 KiB chunks for new files, after measuring.
5. Fix the two reader bugs in the same patch, because it cannot work reliably without them.
6. The toolkit uses real processes and its own SSTable parser.
7. The digest and scrub fixes are commits of their own, because they do not depend on the rest.

## Source files of the patch

| File (`src/java/org/apache/cassandra/`) | Purpose |
|---|---|
| `io/util/ChunkChecksums.java` | new: checksums in memory |
| `io/util/ChecksummedChunkReader.java` | new: verified reads |
| `io/util/FileHandle.java` | selects the reader |
| `io/util/ChecksummedSequentialWriter.java` | order of writing, rewind, chunk size |
| `io/util/RandomAccessReader.java` | double release |
| `io/util/ChecksumWriter.java`, `io/compress/CompressedSequentialWriter.java` | right digest after a rewind |
| `db/ColumnFamilyStore.java` | scrub takes suspect files |
| `io/sstable/AbstractSSTableIterator.java` | hidden corruption error |
| `io/sstable/format/{SortedTableReaderLoadingBuilder,SortedTableWriter}.java`, `big/`, `bti/` | open files with checksums |

Tests: `SilentCorruptionTest`, `ChecksummedChunkReaderTest`, `CorruptionPropagationTest` are new. `ScrubTest`, `ScrubToolTest`,
`SSTableCursorReaderCopyCellValueTest` and `SSTableCursorReaderCorruptCellCountTest` were adjusted.

## Results

[Reliability](03-reliability.md) and [performance](04-performance.md). Summaries are not repeated here, so that there is only
one place to keep correct.

## Failures on the way, and what solved them

| Problem | Cause | Solution |
|---|---|---|
| Healthy data reported as corrupt during compaction | checksum written after the data, file opened in between | write it before |
| Healthy data reported as corrupt after scrub | `CRC.db` not rewound | rewind, buffer the partial chunk again |
| Corruption appeared as `NullPointerException` | error handler used a file that was never opened | null check |
| Reads hung after an earlier read had failed | reader released a cached buffer twice | forget the buffer when it is released |
| Four existing test classes failed | they damage uncompressed files and expect the parser to notice | disable checks where the parser is the subject |
| Random failures in the parallel test runs | Byteman agents and port 7012 shared by the copies | run each failed class again alone, on both builds |
| A regression run seemed to hang | `CompactionControllerTest` takes four minutes and is slow on the original too; we stopped it after 90 seconds and first documented a hang | waited; it passes |
| Toolkit looped for minutes | `position += read()` in Python | read first, then add |
| Original "crashed" on random faults | the Python driver cannot decode damaged `text` | `blob` column |
| Original passed the chaos test | values overwritten before they were read again | slower writers, more keys |
| Recovery did nothing, reported success | `nodetool scrub` skips suspect files | first `sstablescrub`, then fixed in the fourth commit |
| Cassandra's tests disturbed each other | shared ports and agents | one container per group (`linux/regression.sh`) |
| Test classes "crashed" on Linux | the memory limit of the containers | run alone; they pass |
| Benchmark showed no cost | the load generator was the limit | compare CPU per operation |
| No measurement of disk reads without administrator rights | `purge` needs them | `msync(MS_INVALIDATE)` for one file |
| The benchmark crashed on x86 | Cassandra deletes replaced files a moment after the compaction reports success | wait until one file is left |
| `chaos` passed on x86 without damaging anything | a restart takes most of a minute there, so 60 seconds had two events | a run without damage is a violation now; 15 minutes on x86 |
| A node refused to start after 46 and 54 minutes of the soak on x86 | a forced exit during a compaction in `system_schema`; an existing bug of Cassandra, reproduced on the original ([related bugs](../contribution/related-bugs.md), 7) | the toolkit removes the unfinished transaction as an operator would, and records it. Four more hours reached the end without needing it |
| 4.0.21 does not start | its JNA has no library for Apple silicon | run on Linux |

## Open work, in order of value

1. Ask the maintainers on CASSANDRA-12682 before investing more.
2. Complete CI of Cassandra.
3. Own servers with real disks. (Virtual x86 machines at GitHub are done.)
4. Submit the two reader fixes, the digest and scrub separately ([related bugs](../contribution/related-bugs.md)).
5. Rebuild a damaged `CRC.db` inside Cassandra when the digest matches, if the maintainers want it. Until then `integritycore rebuild-checksums`.
6. A soak test over days, a data set of hundreds of gigabytes.
7. `bti` does not mark a file suspect when a partition header is damaged.
8. Make the chunk size configurable, if the maintainers want it.

## Needs a decision of the author

Making this repository public, contacting the Cassandra project, and submitting the patch. The commits contain the placeholders
`<author>` and `<reviewer>`.
