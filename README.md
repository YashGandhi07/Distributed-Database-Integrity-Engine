# IntegrityCore

Apache Cassandra writes checksums for uncompressed tables and never looked at them when reading. A damaged value was
returned as if it were right, copied to healthy replicas by read repair, and given a fresh, valid checksum by compaction
([CASSANDRA-12682](https://issues.apache.org/jira/browse/CASSANDRA-12682),
[CASSANDRA-10154](https://issues.apache.org/jira/browse/CASSANDRA-10154)).

This repository has a patch and a toolkit which shows the problem and the fix on real clusters.

| | Original | Patched |
|---|---|---|
| Wrong answers after damaging 10 values on one of three replicas | 10 | 0 |
| Replicas damaged afterwards | 3 | 1 |
| Random faults that silently gave wrong or missing data | 99 of 200 | 0 of 200 |
| Damaged values hidden by compaction | 10 of 10 | 0 |

The price: reads of damaged data fail, and each small read costs more CPU, because a whole chunk is checked.

**Status: 0.1, a research project tested on one Mac.** The patch has not been submitted to or reviewed by the Cassandra project.
Do not use it in production. The records behind the table, the benchmarks and further experiments are still being reviewed
and will follow in later releases; until then, repeat the experiments with the commands below.

The behaviour was described by others: the reporters of the two issues, and Ganesan et al., *Redundancy Does Not Imply
Fault Tolerance*, FAST 2017.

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
integritycore run --help                 # compaction, random-faults, recovery, chaos
integritycore replay runs/original-propagation-off-1.json --source upstream/cassandra
integritycore verify /path/to/table      # read-only checksum check without Cassandra
integritycore report runs/*.json
```

The exit status is 0 if the integrity checks hold, 1 if one is violated and 2 if the run failed. Clusters listen on
127.0.0.1 only, and faults can be injected only into files of clusters the toolkit has created.

## Contents

| | |
|---|---|
| `integritycore/` | fault injection, clusters, experiments, verification, reports |
| `tests/` | regression tests of the toolkit; they need no Cassandra |
| `contribution/` | the patch for Cassandra with its own regression tests, and the [root cause](contribution/root-cause.md) |

Apache License 2.0. Apache Cassandra is a trademark of the Apache Software Foundation, which is not involved in this
project. Large parts were written with an AI assistant (Claude) and checked by the experiments described here.
