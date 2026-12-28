# IntegrityCore milestones

A box is ticked only when there is evidence for it.

## Phase 1: research
- [x] Issues, related work, source and paper ([research](docs/01-research.md))

## Phase 2: reproduce
- [x] Cassandra trunk `c2432d3e5ce6` built locally, without system-wide changes
- [x] One node: damaged value returned; three nodes: spread by read repair; hidden by compaction ([results](docs/03-reliability.md))
- [x] Control: compressed table detects the same damage
- [x] Automated tests which fail on the original: 11 of 14 in `SilentCorruptionTest`, and `CorruptionPropagationTest`

## Phase 3: fix
- [x] Alternatives compared ([architecture](docs/02-architecture.md)); patch in four commits
- [x] Outstanding scrub problems: wrong digest, and suspect files skipped
- [x] New tests pass; 397 existing test classes around storage pass on Linux; checkstyle passes

## Phase 4: reliability and performance
- [x] Propagation, compaction, random faults, recovery, concurrent chaos, old file versions 4.1 and 5.0
- [x] Performance: 3 builds, 5 rounds, cached and from disk ([results](docs/04-performance.md))
- [x] Linux, on arm64 in Docker: every experiment, benchmark and Cassandra's storage tests
- [x] Linux on x86-64, on GitHub's machines: every experiment, benchmark, and the tests of this change; Cassandra 6.0 as well
- [ ] Benchmarks on real servers
- [x] Network partitions with both sides in use (inside one process)
- [x] Compared with the workarounds `NoopCompressor` and LZ4
- [ ] Soak test over days, data sets of hundreds of gigabytes
- [ ] Complete Cassandra CI
- [x] Files of 4.0, on Linux

## Phase 5: toolkit
- [x] Fault injection, offline verification, clusters, replay, benchmark, reports, command line, 36 tests
- [x] CI configuration written
- [x] CI executed on GitHub, with lint, secret scan and dependency check
- [x] PersonalCloud connector, independent of Cassandra

## Phase 6: upstream package
- [x] Patch applies to a clean checkout; root cause, pull request text, related bugs ([contribution](contribution/))
- [ ] Submitted: **needs the approval of the author**

## Phase 7: teaching
- [x] 20 lessons ([start](docs/learning/README.md)) and the [handoff](docs/PROJECT_HANDOFF.md)
- [ ] The author has worked through them
