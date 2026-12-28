# Evidence

One record per run: parameters, seed, Cassandra commit, environment and result. `integritycore report evidence/*/*.json` summarises them,
`python evidence/totals.py` adds them up.

| Folder | Where it ran |
|---|---|
| `runs/` | macOS, Apple M5 |
| `linux/` | Linux on arm64, in Docker on the same Mac |
| `x86/` | Linux on x86-64, GitHub's machines with 2 cores and 8 GB (`.github/workflows/cluster.yml`) |
| `x86-6.0/` | the same, with the branch `cassandra-6.0` at `b8351da35393` instead of trunk |

`totals.py` today:

```
original, lz4: 5 runs, 5 hold every check; 2,025,168 verified reads: 1,977,868 correct, 0 wrong, 0 missing, 47,300 failed; recovered 0 of 0 cycles
original, noop: 7 runs, 7 hold every check; 285,674 verified reads: 270,043 correct, 0 wrong, 0 missing, 15,631 failed; recovered 1 of 1 cycles
original, off: 34 runs, 1 hold every check; 4,923,013 verified reads: 4,900,587 correct, 4,667 wrong, 1,329 missing, 16,430 failed; recovered 0 of 31 cycles
patched: 62 runs, 62 hold every check; 18,463,871 verified reads: 17,819,908 correct, 0 wrong, 0 missing, 643,963 failed; recovered 40 of 40 cycles
all: 25,697,726 verified reads; 129,490,333 benchmark reads
```

Reads fail in these runs because data was damaged on purpose. Runs that failed themselves have no record: two soaks, see [reliability](../docs/03-reliability.md). The logs of the four soaks
of 28 December, all nodes included, are attached to the release `v0.3.0` with their SHA-256.

Labels: `all-fixes` is `patched16` with `contribution/startup-and-suspect.patch`. `original` is trunk `c2432d3e5ce6`, `patched` has the first commit of the patch (64 KiB chunks), `patched16` two commits. `linux-patched-final` has all four, tree `8890aacaf2`; the streaming and recovery runs of seed 1 and 11 as well. On x86 both
builds are made from the public source and `contribution/CASSANDRA-12682.patch`; on trunk the script stops unless the result is that tree.
The records of `patched` name the commit before its message and `NEWS.txt` were amended; its source code is the same.

Logs of the Java tests are large and stay local (`evidence/*.log`, not in git).
