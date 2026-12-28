# IntegrityCore: Distributed Database Integrity Engine

Finding and fixing silent data corruption in Apache Cassandra.

Cassandra stores a checksum for every chunk of an uncompressed table, but never checks it when the data is read. If a disk or a cable damages a value, Cassandra returns the damaged value as if it were correct, copies it to healthy replicas through read repair, and gives it a new, valid checksum at the next compaction ([CASSANDRA-12682](https://issues.apache.org/jira/browse/CASSANDRA-12682), [CASSANDRA-10154](https://issues.apache.org/jira/browse/CASSANDRA-10154)).

This repository contains a patch that verifies those checksums, and a Python toolkit that damages real clusters on purpose and measures what comes back.

![One damaged replica, before and after the patch](docs/assets/diagrams/propagation.png)

> **Status:** research project, not for production use. The patch has not been submitted to, reviewed by or accepted by the Apache Cassandra project. The two issues were reported by others; [research](docs/01-research.md) gives the credits.

## Results

| Uncompressed tables | Original | Patched |
|---|---|---|
| Wrong answers after ten values are damaged on one of three replicas | 10 | 0 |
| Replicas that hold the damage afterwards | 3 | 1 |
| Random faults that gave wrong or missing data without an error | 159 of 320 | 0 of 400 |
| Damaged values that compaction hid behind valid checksums | 10 of 10 | 0 |
| Cycles of damage and recovery that brought all data back | 0 of 31 | 40 of 40 |
| Wrong values in one hour of load with constant damage (x86-64) | 3,049 | 0, in each of three hours |

Every number comes from a record in [`evidence/`](evidence/README.md) that names the seed, the parameters and the Cassandra commit.

**What it costs.** Reads of damaged data now fail instead of returning something wrong. A small read takes about 8% more CPU (23% for files written before the patch) and, on Linux, reads 1.8 to 1.9 times as many bytes from disk. A node can refuse to start if it meets damage while starting, as was always the case for compressed tables.

**Who needs it.** New tables are compressed by default, and compressed tables have always been checked. The patch protects tables that were created without compression, including the files they already have, without a schema change or a rewrite.

## How it works

The patch adds a reader between Cassandra's file access and its callers. It loads `CRC.db`, reads whole chunks and compares each with its checksum before any byte is used. The file format does not change.

![Checksum verification](docs/assets/diagrams/verification.png)

The toolkit starts real Cassandra processes, writes data whose correct values it can compute again, damages files, and compares every answer. It reads the files on disk with its own parser, so it can judge any build from outside.

![Test setup](docs/assets/diagrams/cluster.png)

| Part | Technology |
|---|---|
| Patch | Java 17: 13 source files and 8 test files, in four commits |
| Toolkit | Python 3.11+, the DataStax driver, pytest, Hypothesis |
| Test platforms | macOS and Linux on arm64, Linux on x86-64; Cassandra trunk and 6.0 |
| Automation | GitHub Actions, Docker |

Design decisions and alternatives are in [architecture](docs/02-architecture.md).

## A fault-injection run

The same experiment on both builds, with the same seed. Waiting time is shortened; the output is unedited.

![Fault injection on the original and the patched build](docs/assets/demo/propagation.gif)

## Install

You need Python 3.11 or newer, JDK 17, Apache Ant and about 5 GB of disk space.

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"

git clone --recurse-submodules https://github.com/apache/cassandra.git upstream/cassandra
cd upstream/cassandra && git checkout --recurse-submodules c2432d3e5ce6 && ant jar && cd ../..

cp -R upstream/cassandra upstream/cassandra-patched
cd upstream/cassandra-patched && git am ../../contribution/CASSANDRA-12682.patch && ant jar && cd ../..
```

No configuration is needed. Clusters listen on 127.0.0.1 only, and faults can be injected only into files of clusters the toolkit has created. For Linux in Docker, see `linux/run.sh`.

## Use

```sh
# Damage one replica and see what the cluster answers
integritycore run propagation --source upstream/cassandra-patched --seed 1

# Other experiments: compaction, random-faults, recovery, streaming, startup, chaos
integritycore run chaos --source upstream/cassandra-patched --seconds 600

# Repeat a recorded run with the same seed
integritycore replay evidence/runs/original-propagation-off-1.json --source upstream/cassandra

# Check the files of any table without Cassandra; read-only
integritycore verify /path/to/table

# Write a damaged CRC.db again, only if a second checksum proves the data intact; stop the node first
integritycore rebuild-checksums /path/to/table/pa-1-big-Data.db
```

A run exits with 0 if all integrity checks hold, 1 if one is violated and 2 if the run itself failed.

## Performance

![Bytes read from disk](docs/assets/charts/disk-per-read.png)

![CPU per read](docs/assets/charts/cpu-per-read.png)

`NoopCompressor` gives the same protection today, without a patch, to anyone who can change the schema and rewrite the data. The patched build reads about a fifth fewer bytes than that. Throughput, latency, method and measurement noise are in [performance](docs/04-performance.md).

## Reliability

![How often damage went unnoticed](docs/assets/charts/silent-errors.png)

- **Load with faults:** in five one-hour runs of the patched build no wrong value was returned. Three ran to the end. Two stopped when a node refused to start; in the one whose log was kept, the cause was an existing Cassandra bug.
- **That bug is fixed separately:** [`startup-and-suspect.patch`](contribution/startup-and-suspect.patch) contains it and one more small fix, each with a regression test. [Related bugs](contribution/related-bugs.md) lists all seven that were found on the way.
- **Recovery:** `nodetool scrub --skip-corrupted` and a full repair bring the data back while the node is running.

Every experiment, with its limits, is in [reliability](docs/03-reliability.md).

## Tests

```sh
pytest                                    # 40 tests of the toolkit, 10 seconds
cd upstream/cassandra-patched
ant testsome -Dtest.name=org.apache.cassandra.io.sstable.SilentCorruptionTest
```

![Test output](docs/assets/demo/tests.png)

`SilentCorruptionTest` has 16 tests, of which 13 fail on the original. 397 of Cassandra's own test classes around storage (3,843 tests) pass on the patched build.

## Known limitations

- A read of damaged data fails; it is not repaired automatically. An operator has to scrub and repair.
- A missing `CRC.db` means unchecked reads, with a warning in the log.
- Damage that happens in memory, before the checksum is written, cannot be found.
- Not tested: dedicated servers, network storage, terabytes of data, load over days, clusters across machines, and Cassandra's complete test suites.
- Nobody outside the project has reviewed it.

More in [known limitations](docs/learning/17-known-limitations.md).

## Documentation

| | |
|---|---|
| [Review guide](docs/REVIEW.md) | where to start, the claims, and how to doubt them |
| [Engineering audit](docs/FINAL_ENGINEERING_AUDIT.md) | what is verified, and what is not |
| [Research](docs/01-research.md), [architecture](docs/02-architecture.md), [reliability](docs/03-reliability.md), [performance](docs/04-performance.md) | the work in detail |
| [Contribution package](contribution/README.md) | patches, root cause, text of the pull request |
| [Lessons](docs/learning/README.md) | 20 lessons, from storage engines to this patch |

`integritycore cloud` checks a server of my separate project PersonalCloud from outside in the same way; see `integritycore cloud --help`. The projects share no code.

## License

Apache License 2.0. Apache Cassandra is a trademark of the Apache Software Foundation, which is not involved in this project. Large parts were written with an AI assistant (Claude) and checked by the experiments described here.
