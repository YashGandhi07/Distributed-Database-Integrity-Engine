# For a reviewer

| | |
|---|---|
| Repository | `https://github.com/YashGandhi07/Distributed-Database-Integrity-Engine` (private: ask the owner for read access, or for an archive made with `git archive`) |
| Version | the tag `v0.4.0` |
| Based on | Apache Cassandra trunk `c2432d3e5ce6`; patched tree `8890aacaf2` |
| CI | [Actions](https://github.com/YashGandhi07/Distributed-Database-Integrity-Engine/actions/workflows/ci.yml): 40 tests on Python 3.11 and 3.14, lint, secrets, dependencies. [Clusters on x86](https://github.com/YashGandhi07/Distributed-Database-Integrity-Engine/actions/workflows/cluster.yml), started by hand, builds Cassandra with and without the patch and runs every experiment |
| How it was made | with an AI assistant; disclosed in the patch as the Cassandra project asks |
| Upstream | not submitted, not reviewed by Apache |

## Read in this order

1. [Research](01-research.md): the issue, who found it, what exists
2. [Architecture](02-architecture.md) with diagrams, then `contribution/CASSANDRA-12682.patch`, four commits that stand alone
3. [Reliability](03-reliability.md), [performance](04-performance.md), [known limitations](learning/17-known-limitations.md), [audit](FINAL_ENGINEERING_AUDIT.md)

## Claims, and what stands behind them

| Claim | Evidence | How to doubt it |
|---|---|---|
| The original returns, spreads and hides damaged values | `evidence/*/*original-propagation-off*`, `*original-compaction-off*` | run it yourself: two commands below |
| The patched build never returned a wrong value | all records of patched builds, added up by `evidence/totals.py` | is the comparison right? `Dataset.value` and `read_all` in `integritycore/` |
| It recovers by scrub and repair | `*patched*recovery*` | only small tables, three nodes |
| It reads 1.8 to 1.9 times as much for small reads on Linux | `evidence/linux/bench2-*`, `evidence/x86/bench-*` | the CPU numbers from x86 are mostly noise; [performance](04-performance.md) says so |
| It adds a way not to start | `evidence/runs/*startup*` | are there more? |
| The two bugs in `startup-and-suspect.patch` are real and fixed | `python contribution/reproduce-startup.py TREE`, and one test each in the patch | is cleaning `system_schema` in `StartupChecks` early enough on every path of starting? |

## Questions we would like answered

1. Can a reader ever see data for which the checksum isn't written yet (`ChecksummedSequentialWriter`, early open)?
2. Is the lifetime of the native memory in `ChunkChecksums` right in every path that fails?
3. Should an unreadable `CRC.db` stop the node, as it does now and as `CompressionInfo.db` does, only give a warning, or rebuild the file when `Digest.crc32` matches ([trade-offs](03-reliability.md))?
4. Is there a kind of read of an uncompressed `Data.db` that still goes around the check?
5. Do the measurements support the sentences written about them?

Please write findings as issues in the repository, or as a text file: what you did, what you expected, what happened, how bad you think it is.
They will be published with their answers. What nobody outside has checked is called unreviewed until then.

## Try it

| Command | Expect | About |
|---|---|---|
| `pytest -q` | 40 passed | 10 s |
| `integritycore report evidence/*/*.json` and `python evidence/totals.py` | every number of the documents, computed again from the records | seconds |
| Setup in the [README](../README.md), then `integritycore run propagation --source upstream/cassandra --seed 1` | exit status 1: the original returns and spreads wrong values | 2 min after the build |
| the same with `upstream/cassandra-patched` | exit status 0 | 2 min |

## Where to look hardest

- The order in which data and checksums are written, because files are opened while they are being written.
- What happens when a node starts on damaged files: [reliability](03-reliability.md), "Starting with damaged files", and [related bugs](../contribution/related-bugs.md), 7.
- Whether failing a read is acceptable as the default for tables that never failed before.
- The comparison with `NoopCompressor`: it gives the same protection today for whoever is willing to change the schema.
- The measurements come from one Mac and from small shared x86 machines, not from servers.
