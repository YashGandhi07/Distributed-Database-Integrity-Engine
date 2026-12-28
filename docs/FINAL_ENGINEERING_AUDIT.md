# Final engineering audit

28 December 2026. Written by the project about itself; nobody outside has reviewed it. Status words:

- **Verified:** ran, with the evidence named
- **Partially verified:** works, but not everything was tried
- **Failed:** nothing has this status today. What failed on the way is in the [handoff](PROJECT_HANDOFF.md)
- **Not implemented:** with the reason
- **Awaiting user approval**

For somebody who checks this from outside: [review guide](REVIEW.md).

Cassandra trunk `c2432d3e5ce6`; patched tree `8890aacaf2` (four commits, contained in `contribution/CASSANDRA-12682.patch`).

## Components

| Component | Where | Status | Evidence |
|---|---|---|---|
| Uncompressed files are checked on each kind of read | `io/util/ChecksummedChunkReader`, `FileHandle` | **Verified** | `SilentCorruptionTest`: 16 of 16 pass, 13 of 16 fail on trunk |
| 16 KiB checksum chunks, old files still readable | `DataIntegrityMetadata`, `ChecksummedSequentialWriter` | **Verified** | `ChecksummedChunkReaderTest` 8 of 8; compatibility below |
| Right digest after scrub | `ChecksumWriter`, `CompressedSequentialWriter` | **Verified** | `CompressedSequentialWriterTest` 17 of 17; 6 fail without it |
| Online scrub of suspect files | `ColumnFamilyStore` | **Verified** | recovery with seed 11: the original leaves the damaged file and ends with 4 wrong and 12 missing keys; patched: none |
| Files written by 4.0.21, 4.1.12 and 5.0.9 | | **Verified** | `evidence/linux/*compatibility*`: 5,000 of 5,000 keys correct each; after damage 0 wrong |
| Damage isn't copied by read repair | | **Verified** | `propagation`, `CorruptionPropagationTest`, also during a partition |
| Compaction doesn't hide damage | | **Verified** | `compaction`: 10 of 10 hidden on trunk, 0 patched |
| Streaming and full repair | | **Verified** | `streaming`: 10 wrong on trunk, 0 patched; repair reports an error |
| Crash recovery, restarts | | **Verified** | `chaos`: with the patch 0 wrong in every run: three hours on x86 with 404 faults, 6,299,717 correct reads; 15 minutes on macOS with 191 faults, 4,520,856. Without it 3,049 wrong in one hour on x86. Two earlier hours stopped when a node refused to start (limit 6) |
| Starting with damaged files | `integritycore run startup`, `rebuild-checksums` | **Verified, with a cost** | the patch adds two ways not to start (limits 2 and 7); LZ4 has both. The way out was tested: both refused nodes start again with 1,000 of 1,000 values correct and `CRC.db` the same as Cassandra's: [trade-offs](03-reliability.md#starting-with-damaged-files) |
| x86-64 | `.github/workflows/cluster.yml` | **Verified** | every experiment on both builds with a new seed, old files, 68 tests of Cassandra, 60 benchmark measurements: `evidence/x86/` |
| Cassandra 6.0 | branch `cassandra-6.0`, `b8351da35393` | **Verified** for `propagation`, `compaction`, `random-faults`, `recovery`, `streaming` and the 68 tests | `evidence/x86-6.0/`. The source changes apply unchanged; `NEWS.txt` and `CHANGES.txt` need their own text. They don't apply to 5.0 |
| Two existing bugs found on the way | `contribution/startup-and-suspect.patch` | **Verified** on trunk | one regression test each: fail on trunk, pass with the fix. A real node: the original refuses its second start, the fixed build starts. With all patches together: 44 tests of the 3 classes concerned, and 2 minutes of `chaos` with 697,742 correct reads, 0 wrong. Around it, 116 tests in 5 classes. The complete regression was not repeated with this patch, nor was 6.0 |
| Recovery of damaged data | | **Verified** | 40 of 40 cycles brought all values back with the patch, 0 of 31 without |
| Existing tests of Cassandra | `linux/regression.sh` | **Partially verified** | 397 classes around storage, 3,843 tests, pass; 23 skipped by Cassandra. The complete suites need CI capacity |
| Fault injection toolkit | `integritycore/` | **Verified** | 40 tests in CI; every run repeatable by seed |
| Benchmarks | `docs/04-performance.md` | **Partially verified** | one Mac (macOS, and Linux in Docker) and shared x86 machines; no real servers. 60 measurements on each Linux with exact CPU times: original, patched, `NoopCompressor`, LZ4 |
| PersonalCloud connector | `integritycore/cloud.py` | **Verified** | `tests/test_cloud.py` in CI; 27 December against the live server: 42 correct, 0 wrong, 3 not yet in a backup |
| Reads that repair damage by themselves | | **Not implemented** | a damaged read fails; the operator scrubs and repairs |
| Security | whole history, dependencies | **Partially verified** | gitleaks over the whole history and pip-audit run with each change and each month in CI: nothing found. Clusters listen on 127.0.0.1 only. No outside review |
| Submission to Apache | `contribution/` | **Awaiting user approval** | prepared. Nobody at Apache has seen or accepted it |

## Commands

```bash
pytest -q                                                        # 40 passed
linux/run.sh setup                                               # copies the built trees into a Docker volume
linux/run.sh integritycore run propagation --source upstream/cassandra-patched --seed 2026
linux/regression.sh cassandra-patched16 3                        # 397 classes, about 80 minutes
integritycore report evidence/*/*.json                           # every number again from the records
python evidence/totals.py                                        # and their sums
gh workflow run cluster.yml                                      # everything on x86, about six hours of machine time
```

The patch was applied with `git am` to a clean checkout of `c2432d3e5ce6`; the result is the tested tree, bit for bit.

## Code

| | |
|---|---|
| Patch, source | 13 files, 432 lines added, 18 removed |
| Patch, tests | 8 files, 871 lines added, 3 removed |
| Toolkit with tests and scripts | 2,228 lines |
| Repeated code (jscpd) | 0% |
| Complexity (radon) | average 2.8; the highest is `cloud.verify`, 15. The former command line `main` (34), `verdict` (24) and the report were split; all stored records give the same text and checks as before |
| Coverage of the unit tests | 53%. Faults, file checks, reports and the connector 91 to 97%; clusters, experiments and benchmarks 15 to 43%, because they need real Cassandra processes and are exercised by the recorded runs instead |

The checkstyle rules of Cassandra pass on the patched tree.

## What the patch is worth, honestly

New tables are compressed by default, and compressed tables always had checksums. The same protection exists today, without any patch, through
`NoopCompressor`. On Linux it reads 21.8 KB from disk per operation, the patched build 17.3 KB and the original 9.7 KB.
The patch is for tables that were created without compression: it protects them after an upgrade, **including the files they already have**,
without changing the schema or rewriting data. Whether that is worth a change of behaviour is a question for the maintainers.

## History of publication

Each milestone went through its own pull request and CI: 1 stable core, 2 regression tests (#1), 3 fault injection (#2),
4 benchmarks (#3), 5 compatibility (#4), 6 PersonalCloud connector (#5), 7 documentation (#6). CI stopped #3 once: on Linux the tool measured CPU time
in whole seconds. It was corrected, and the [performance document](04-performance.md) names the effect on earlier numbers.

## Known limits

1. Reads of damaged data fail instead of being repaired by themselves. The operator has to scrub and repair.
2. A missing `CRC.db` means unchecked reads, with a warning. An empty one, or one with a damaged beginning, stops the node from starting although the data is
   good. `integritycore rebuild-checksums` writes either again if `Digest.crc32` proves the data; checks are never switched off for good.
3. With `bti`, damage in a partition's header doesn't mark the file as suspect: an existing bug, fixed in the same separate patch.
4. Damage in memory before the checksum is written can't be found.
5. Cost: small reads from disk on Linux read 1.8 to 1.9 times as much.
6. A node that is stopped by corruption while starting can leave an unfinished compaction of a system table, and refuse a later start. This is an existing bug.
   It is not fixed by the checksum patch but by `contribution/startup-and-suspect.patch`: [related bugs](../contribution/related-bugs.md), 7.
7. Damaged data met while a node starts now stops it: 34 of 123 starts in two hours of constant damage on x86, LZ4 on the original 13 of 53, uncompressed on the
   original 0 of 66. It needs `sstablescrub` and a repair.
8. Not tested: own servers, real disks, terabytes, days of load, clusters over several machines.

## Cost

$0: one Mac, and GitHub within its free minutes.

## Actions for the author

0. Optional: switch on the daily check of PersonalCloud, in this folder:
   `gh variable set CLOUD_URL --body https://PROJECT.supabase.co/functions/v1/api` and
   `gh secret set INTEGRITYCORE_CLOUD_TOKEN < ../personal-cloud/.tools/integrity-token`
1. Read `contribution/pull-request.md`, then decide about asking on CASSANDRA-12682.
2. Work through [the lessons](learning/README.md) before any discussion there: the questions will be about the code.
