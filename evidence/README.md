# Evidence

`runs/` (macOS) and `linux/` have one record per run: parameters, seed, Cassandra commit, environment and result. Summarise them with
`integritycore report evidence/runs/*.json`.

Labels: `original` is trunk `c2432d3e5ce6`, `patched` has the first commit of the patch (64 KiB chunks), `patched16` two commits. `linux-patched-final` has all four, tree `8890aacaf2`; the streaming and recovery runs of seed 1 and 11 as well.
The records of `patched` name the commit before its message and `NEWS.txt` were amended; its source code is the same.

Logs of the Java tests are large and stay local (`evidence/*.log`, not in git).
