# For a reviewer

| | |
|---|---|
| Repository | `https://github.com/YashGandhi07/IntegrityCore` (private: ask the owner for read access, or for an archive made with `git archive`) |
| Version | the tag `v0.1.0` |
| Based on | Apache Cassandra trunk `c2432d3e5ce6`; patched tree `8890aacaf2` |
| CI | [Actions](https://github.com/YashGandhi07/IntegrityCore/actions/workflows/ci.yml): 37 tests on Python 3.11 and 3.14, lint, secrets, dependencies. [Clusters on x86](https://github.com/YashGandhi07/IntegrityCore/actions/workflows/cluster.yml), started by hand, builds Cassandra with and without the patch and runs every experiment |
| How it was made | with an AI assistant; disclosed in the patch as the Cassandra project asks |
| Upstream | not submitted, not reviewed by Apache |

## Read in this order

1. [Research](01-research.md): the issue, who found it, what exists
2. [Architecture](02-architecture.md) with diagrams, then `contribution/CASSANDRA-12682.patch`, four commits that stand alone
3. [Reliability](03-reliability.md), [performance](04-performance.md), [known limitations](learning/17-known-limitations.md), [audit](FINAL_ENGINEERING_AUDIT.md)

## Try it

| Command | Expect | About |
|---|---|---|
| `pytest -q` | 37 passed | 10 s |
| `integritycore report evidence/*/*.json` and `python evidence/totals.py` | every number of the documents, computed again from the records | seconds |
| Setup in the [README](../README.md), then `integritycore run propagation --source upstream/cassandra --seed 1` | exit status 1: the original returns and spreads wrong values | 2 min after the build |
| the same with `upstream/cassandra-patched` | exit status 0 | 2 min |

## Where to look hardest

- The order in which data and checksums are written, because files are opened while they are being written.
- Whether failing a read is acceptable as the default for tables that never failed before.
- The comparison with `NoopCompressor`: it gives the same protection today for whoever is willing to change the schema.
- The measurements come from one Mac and from small shared x86 machines, not from servers.
