# Evidence

One record per run: parameters, seed, Cassandra commit, environment and result. `integritycore report evidence/*/*.json` summarises them,
`python evidence/totals.py` adds them up.

| Folder | Where it ran |
|---|---|
| `runs/` | macOS, Apple M5 |
| `linux/` | Linux on arm64, in Docker on the same Mac |
| `x86/` | Linux on x86-64, GitHub's machines with 2 cores and 8 GB (`.github/workflows/cluster.yml`) |
| `x86-6.0/` | the same, with the branch `cassandra-6.0` at `b8351da35393` instead of trunk |

Labels: `original` is trunk `c2432d3e5ce6`, `patched` has the first commit of the patch (64 KiB chunks), `patched16` two commits. `linux-patched-final` has all four, tree `8890aacaf2`; the streaming and recovery runs of seed 1 and 11 as well. On x86 both
builds are made from the public source and `contribution/CASSANDRA-12682.patch`; on trunk the script stops unless the result is that tree.
The records of `patched` name the commit before its message and `NEWS.txt` were amended; its source code is the same.

Logs of the Java tests are large and stay local (`evidence/*.log`, not in git).
