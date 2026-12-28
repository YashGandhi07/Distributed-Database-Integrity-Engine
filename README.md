# IntegrityCore

Apache Cassandra writes checksums for uncompressed tables and never looked at them when reading. A damaged value was
returned as if it were right, copied to healthy replicas by read repair, and given a fresh, valid checksum by compaction
([CASSANDRA-12682](https://issues.apache.org/jira/browse/CASSANDRA-12682),
[CASSANDRA-10154](https://issues.apache.org/jira/browse/CASSANDRA-10154)).

This repository has a patch, a toolkit which proves the problem and the fix on real clusters, and lessons that explain
everything from the beginning.

| | Original | Patched |
|---|---|---|
| Wrong answers after damaging 10 values on one of three replicas | 10 | 0 |
| Replicas damaged afterwards | 3 | 1 |
| Random faults that silently gave wrong or missing data | 159 of 320 | 0 of 400 |
| Damaged values hidden by compaction | 10 of 10 | 0 |
| Cycles of damage and recovery that brought all data back | 0 of 31 | 40 of 40 |

The price: reads of damaged data fail, a small read costs about 8% more CPU (23% for files written before the patch), and on Linux
it reads 1.8 to 1.9 times as much from disk. New tables don't need any of this: compression, the default, always checked. The patch
protects tables that were made without it, including the files they already have.
[Reliability](docs/03-reliability.md) · [Performance](docs/04-performance.md)

**Status:** research project, tested on one Mac, on Linux in Docker and on x86 machines at GitHub, with Cassandra trunk and 6.0. The patch has not been submitted to or reviewed by the Cassandra project.
Do not use it in production. The issues were found by others; see [research](docs/01-research.md) for credits.

## Setup

Python 3.11+, JDK 17 and Apache Ant.

```sh
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]" && pytest

git clone --recurse-submodules https://github.com/apache/cassandra.git upstream/cassandra
cd upstream/cassandra && git checkout --recurse-submodules c2432d3e5ce6 && ant jar && cd ../..

cp -R upstream/cassandra upstream/cassandra-patched
cd upstream/cassandra-patched && git am ../../contribution/CASSANDRA-12682.patch && ant jar && cd ../..
```

## Use

```sh
integritycore run propagation --source upstream/cassandra --label original --seed 1
integritycore run propagation --source upstream/cassandra-patched --label patched --seed 1
integritycore run --help                 # compaction, random-faults, recovery, streaming, chaos
integritycore replay evidence/runs/original-propagation-off-1.json --source upstream/cassandra
integritycore verify /path/to/table      # read-only checksum check without Cassandra
integritycore rebuild-checksums FILE     # a damaged CRC.db, if the digest proves the data; node stopped
integritycore report evidence/*/*.json
integritycore bench --build original=upstream/cassandra --build patched=upstream/cassandra-patched
```

On Linux through Docker: `linux/run.sh`; see the comments in it.

The exit status is 0 if the integrity checks hold, 1 if one is violated and 2 if the run failed. Clusters listen on
127.0.0.1 only, and faults can be injected only into files of clusters the toolkit has created.

## Contents

| | |
|---|---|
| `integritycore/`, `tests/` | toolkit |
| `contribution/` | patch, root cause analysis and pull request text |
| `evidence/` | records of the runs behind every number |
| `docs/` | [audit: what is verified and what isn't](docs/FINAL_ENGINEERING_AUDIT.md), [research](docs/01-research.md), [architecture](docs/02-architecture.md), results, [handoff](docs/PROJECT_HANDOFF.md) |
| `docs/learning/` | [20 lessons](docs/learning/README.md) |

Apache License 2.0. Apache Cassandra is a trademark of the Apache Software Foundation, which is not involved in this
project. Large parts were written with an AI assistant (Claude) and checked by the experiments described here.

## Verifying a PersonalCloud server

`integritycore cloud URL` checks a separate PersonalCloud server from outside: it stores data it makes up, then compares the live
database, the file storage and a restored backup with its own copy. The projects share no code, and this needs neither Cassandra nor
its driver: `pip install .` is enough. Put a credential with the scopes `verify` and `integrity` in `INTEGRITYCORE_CLOUD_TOKEN`;
`--publish` also files the result in that server's portal. `.github/workflows/cloud.yml` does it once a day.
