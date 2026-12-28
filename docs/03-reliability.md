# Reliability results

Machine: Apple M5, 10 cores, 16 GB, macOS, OpenJDK 17.0.20.1. Cassandra trunk `c2432d3e5ce6` ("original") and the same
with the patch ("patched"). Raw records: `evidence/runs/`. Repeat any of them with
`integritycore replay <record> --source <tree>`.

## Results with real processes

Uncompressed table, 3 nodes (random faults and compaction: 1 node). The final patch has 16 KiB chunks for new files; the build
with only the first commit keeps 64 KiB, as all files written by earlier versions do.

| Experiment | Original | Patched, 64 KiB | Patched, final |
|---|---|---|---|
| 10 values damaged on one replica, greater than the correct ones, read at `ALL` | **10 wrong; damage on all 3 replicas** | 0 wrong; 1,700 of 2,000 reads fail | 0 wrong; 579 fail |
| the same, read at `QUORUM` (other seed) | **4 wrong; 4 values spread to a second replica** | 0 wrong; 359 fail | 0 wrong; 135 fail |
| the same at `ALL`, smaller values | 0 wrong, healed by read repair | 0 wrong; 1,700 fail | – |
| compaction of 10 damaged values | **10 hidden behind valid checksums** | 0 hidden | 0 hidden |
| 200 random faults (5 seeds) | **99 gave wrong or missing data** | 0 of 40 (1 seed) | 0 of 200 |
| 3 cycles of damage, scrub, full repair | **16 keys missing, 1 wrong at the end** | all 1,500 correct each time | all 1,500 correct each time |
| chaos, 70 s, seed 1 | **207 wrong of 148,546 answers** | 0 of 158,349 | 0 of 393,878 |
| chaos, 70 s, seed 2 | **109 wrong of 195,072 answers** | 0 of 141,000 | 0 of 284,837 |
| chaos, 10 minutes, seed 7 | – | – | 0 wrong of 2,984,616; 136,468 reads failed; 131 disturbances |

In no patched run did damage reach another replica. The control, the original with `NoopCompressor`, returned no wrong data
either. So the patch gives uncompressed tables the behaviour compressed tables already had, including its disadvantages.

By kind of fault, original: garbage blocks 50 of 50 silent, bit flips 49 of 50 (one had no effect), zeroed blocks and truncation
0 of 100, because they break the structure of the file and the parser fails.

### On Linux

Linux 7.0 on arm64 with 4 KiB pages, in Docker on the same machine, OpenJDK 17.0.21.1, seed 2026 for everything. Records:
`evidence/linux/`. Repeat with `linux/run.sh setup` and `linux/run.sh sh runs/matrix.sh` (first copy `linux/matrix.sh` to `runs/linux/`).

| Experiment | Original | Patched |
|---|---|---|
| propagation at `ALL`, 10 damaged values | **10 wrong; damage on all 3 replicas** | 0 wrong; 607 of 2,000 reads fail |
| compaction | **10 of 10 hidden behind valid checksums** | 0 hidden |
| 40 random faults | **20 gave wrong or missing data** | 0; all 40 only failed reads |
| 5 cycles of damage, scrub, full repair | **data not all back** | all 1,500 correct each time |
| chaos, 60 s | **726 wrong of 336,876 answers** | 0 of 212,643; 12,054 reads failed |
| copy of a damaged table to an empty node (streaming) | see below | 0 wrong; repair reports an error |
| propagation, tables compressed with `noop` or `lz4` | 0 wrong; damage stays on one replica | not run |

The column "Patched" is from the final build with all four commits; an earlier run with the first two gave the same verdicts.

### A real network partition

`CorruptionPropagationTest.uncompressedDuringPartition` cuts all messages between the damaged replica and the other two, keeps both
sides in use, and heals the network. Run on Linux, in one process with three nodes:

| | Original | Patched |
|---|---|---|
| Asked on the isolated side | **the damaged value** | an error |
| Asked on the majority side | correct, stays available | correct, stays available |
| Read by all three after healing | **the damaged value, now on all three** | an error; healthy replicas unchanged |

Before this, a partition was only approximated by pausing a process.

### A replica that lost its disk

`integritycore run streaming`: ten values are damaged on node 2, node 3 loses its data and is filled by full repair (seed 1, macOS).

| | Damage streamed to node 3 | Reads at `ALL` |
|---|---|---|
| Original | none: streaming always verified `CRC.db` and refused the damaged file | **10 wrong**, from node 2 itself |
| Patched | none | 0 wrong; 579 fail |
| Original with `NoopCompressor` | none | 0 wrong; 503 fail |

In all three the repair reports an error until node 2 is scrubbed. That is right: it could not copy what cannot be verified.

### Files of released versions

Uncompressed tables written by **4.1.12** and **5.0.9** (file version `nb`) were imported into the final build: 5,000 of 5,000
values correct. After damaging 5 values: 0 wrong, 862 reads fail. On Linux the same was done with files of **4.0.21**, 4.1.12 and
5.0.9: 5,000 of 5,000 correct, and after damage 0 wrong and 1,436 failed for each. (4.0.21 does not start on Apple silicon.)

### x86-64, and Cassandra 6.0

Every experiment was repeated with a new seed on GitHub's x86-64 machines, on both builds of trunk. The patch's source changes also apply
unchanged to the branch `cassandra-6.0` (`b8351da35393`), and the experiments gave the same there. They do not apply to `cassandra-5.0`.

| | Trunk, original | Trunk, patched | 6.0, original | 6.0, patched |
|---|---|---|---|---|
| Wrong reads after damaging 10 values on one replica | 10 | 0 | 10 | 0 |
| Healthy replicas damaged by read repair | 2 | 0 | 2 | 0 |
| Damaged values hidden by compaction | 10 of 10 | 0 | 10 of 10 | 0 |
| Random faults with wrong or missing data | 20 of 40 | 0 of 40 | 20 of 40 | 0 of 40 |
| Cycles of damage and recovery that brought all data back | 0 of 10 | 10 of 10 | 0 of 10 | 10 of 10 |
| Wrong reads after a replica was filled by repair | 10 | 0 | 10 | 0 |
| Cassandra's tests of this change (5 classes, 68 tests) | | pass | | pass |

**Under load with faults** (`chaos`: `QUORUM` reads and writes while one replica at a time is damaged, killed, paused, restarted or compacted):

| | Time | Faults | Correct reads | Wrong | Failed |
|---|---|---|---|---|---|
| x86, original | 15 min | 42 | 452,280 | **234** | 0 |
| x86, patched | 15 min | 33 | 436,051 | 0 | 11,007 |
| x86, patched | 1 hour | 111 | 1,830,054 | 0 | 44,362 |
| macOS, patched | 15 min | 191 | 4,520,856 | 0 | 202,664 |

The first hour was started three times with the same seed; one run reached the end. In the other two a node refused to start, after 54 and 46
minutes. The log of the second shows why: the node had been stopped by `disk_failure_policy` in the middle of a compaction of one of Cassandra's own
schema tables, and Cassandra never cleans up after that. It is a bug of the original, reproduced there without the patch
([related bugs](../contribution/related-bugs.md), 7). The log of the first was not kept, so for that one the same cause is likely, not proven.

**Repeated on 28 December 2026**, now with the documented way out built into `chaos` and all logs kept. All four hours reached the end:

| x86, 1 hour each | Faults | Correct reads | Wrong | Failed | Starts | Refused |
|---|---|---|---|---|---|---|
| patched | 111 | 1,631,058 | 0 | 24,310 | 50 | 13 (26%) |
| patched | 182 | 2,838,605 | 0 | 83,091 | 73 | 21 (29%) |
| original | 234 | 2,660,956 | **3,049** | 0 | 66 | 0 |
| original, LZ4 | 130 | 1,971,283 | 0 | 44,885 | 53 | 13 (25%) |

- The unfinished system compaction did not happen again, so **the way out was not needed in these four hours**; it was tested only by reproducing the bug by hand.
  Three patched hours of five have now reached the end, and the two failures remain possible.
- **None of the 47 refused starts was caused by `CRC.db`.** The logs name damaged *data* each time: 46 times a compaction that Cassandra runs while
  starting, once a read for another node. `disk_failure_policy: stop` then ends a process that hasn't finished starting; once it has, the same damage only fails the read.
- **So the patch does bring a startup risk to uncompressed tables: damage can now stop a starting node, about as often as it always could with LZ4.** The original starts every
  time, and returned 3,049 wrong values. `chaos` damages files every few seconds; on a healthy disk this is rare. The way out is under [Recovery](#recovery).

Files of 4.0.21, 4.1.12 and 5.0.9 were read by patched trunk there, too: 5,000 of 5,000 correct each; after damage 0 wrong and 1,435 failed.

### Starting with damaged files

`integritycore run startup`: one node, 1,000 values, one file damaged while the node is stopped (macOS, seed 3026).

| Damaged | Uncompressed, original | Uncompressed, patched | LZ4, original |
|---|---|---|---|
| nothing | starts | starts | starts |
| a value in the data | starts, **1 wrong** | starts, 76 reads fail | starts, 76 reads fail |
| file of checksums missing | starts | starts, with a warning, without checks | **refuses** |
| file of checksums empty | starts | **refuses** | **refuses** |
| first bytes of the checksums | starts | **refuses** | **refuses** |
| half of the checksums cut off | starts | starts, 549 reads fail | **refuses** |
| last checksum | starts | starts, 23 reads fail | starts, 98 reads fail |

The file of checksums is `CRC.db`, or `CompressionInfo.db` for LZ4. **So the patch adds a risk: with an empty or damaged beginning of `CRC.db` the node
doesn't start, although the data is intact.** It did not happen by itself in the soaks above, whose faults only hit data. The original never opens that file. Compressed tables have always had the same risk, and more of it.

**Way out, with verification still on:** `integritycore rebuild-checksums …-Data.db` while the node is stopped. `Digest.crc32` is a second checksum, over the
whole data file. Only if it matches, which proves that the data is what Cassandra wrote, `CRC.db` is calculated again. In the test above both refused nodes then
started with 1,000 of 1,000 values correct, and the file was the same as Cassandra's, byte for byte. The checks are really on again: one byte
of a value damaged after rebuilding made 76 reads fail and none wrong, both for an empty `CRC.db` and for a missing one the node had already run without (28 December, by hand). If the digest doesn't match or is missing, the command refuses:
new checksums would hide real damage. Then the file has to come from another replica (`nodetool repair` after removing it) or from a backup.
Cassandra's own tools don't help here: `sstableverify` and `sstablescrub` of the patched build stop at the same `CRC.db`, and `sstablescrub` still reports success.

What the patch could do instead, and why it doesn't:

| A damaged `CRC.db` at startup | For | Against |
|---|---|---|
| **Stop the node** (now) | Nobody runs unprotected without knowing; the same as for compressed tables | One small damaged file stops a node whose data is good, until an operator acts |
| Start with a warning, read unchecked | Available | The protection is gone, silently for whoever doesn't read logs. **Rejected** as a lasting answer. Deleting `CRC.db` by hand has the same effect: only for an emergency, and until the file is rebuilt |
| Skip the file | Available | Its data would be missing from reads. Rejected |
| Rebuild it inside Cassandra if the digest matches | Safe and automatic | Reads the whole file, minutes for large ones, during startup; new behaviour the maintainers would have to want. The best candidate for later |

## What it costs in availability

**A damaged replica now fails reads instead of lying.** One damaged byte makes 64 KiB of that replica unreadable. The files
in these experiments are small (about 460 KiB), so ten damaged values hit most chunks and the failure rates above are extreme.
Smaller chunks reduce them to about a third.
Relative to a real file of gigabytes the share is tiny, but it is not zero.

A `QUORUM` read fails if it happens to ask the damaged replica, although a third replica is healthy: Cassandra does not try
another replica after an error. This is the same for compressed tables and not changed by the patch.

## Recovery

With the patch, without stopping the node:

1. `nodetool scrub --skip-corrupted <keyspace> <table>` removes the partitions of damaged chunks.
2. `nodetool repair --full <keyspace> <table>` brings them back from the other replicas.

Three cycles of this with seed 11: no damaged file left after step 1, and all 1,500 values correct after step 2.

In the original, for compressed tables too, **`nodetool scrub` does nothing after a read has found the damage**: the file is marked
suspect, scrub skips suspect files and still reports success. There, and when a node with `disk_failure_policy: stop` (the shipped
configuration) refuses to start because it meets corruption, stop the node and use `sstablescrub --skip-corrupted` instead of step 1.

The original could not recover its data in our cycles even with these steps. Damaged bytes were read as valid rows and
deletions, and repair copied them to the healthy replicas.

## Cassandra's own tests

- **397 test classes, 3,843 tests** ran on the final build (four commits) on Linux: everything under `io`, `db/compaction`, `db/streaming`,
  `db/lifecycle`, `db/repair`, `streaming`, `cache` and `tools`, and others that read files. All pass. List and results:
  `evidence/linux/cassandra-tests.txt`; repeat with `linux/regression.sh`.
- Four classes needed a second run. Three were killed by the memory limit of the containers and pass with more memory. `CqlshTest` found only
  Python 3.14, which `cqlsh` doesn't support, and passes with 3.13.
- 23 tests are skipped, all by Cassandra itself: marked `@Ignore`, or only meant for another configuration.
- **Four existing test classes were changed.** They damage uncompressed files and expected the damage to reach the parser. They now set `crc_check_chance = 0`,
  which is what they had in fact relied on. `CompressedSequentialWriterTest` now checks the digest.
- Before, 164 classes ran on macOS on the build with two commits. Four parallel copies of the suite interfered there (Byteman agents, port 7012);
  hence one container per group now.
- `CassandraStreamManagerTest.testSSTableSectionsForRanges` fails now and then, on the unmodified source as well.
- Not run: the complete unit, distributed and Python dtest suites. They need CI capacity.

## Coverage

| Requested | Status |
|---|---|
| Unit, integration, regression | done |
| Multi-node | done: in-JVM and real processes |
| Randomised, property-based | done |
| Concurrent reads and writes, restarts, crashes, compaction | done (`chaos`) |
| Network partition | done: all messages cut with both sides in use, inside one process; pausing a real process in `chaos` |
| Streaming, full repair | done (`streaming`, `recovery`) |
| Backward compatibility | done for 4.0, 4.1 and 5.0 (above) and for the bundled legacy SSTables (`LegacySSTableTest`), which are all compressed |
| Repeated corruption and recovery | done, up to 5 cycles |
| Large data sets | see [performance](04-performance.md); no terabyte-scale test |
| Long-running stress | **short**: five patched hours on x86, of which three reached the end, 15 minutes on macOS. No soak over days |
| Other platforms | Linux on arm64 in Docker; every experiment on x86-64 at GitHub. Not tested: real servers, network storage |
