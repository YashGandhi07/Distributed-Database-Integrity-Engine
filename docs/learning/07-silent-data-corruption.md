# 7. Silent data corruption

**Goal:** know where corruption comes from and why "the disk checks that" is not a sufficient answer.

*Silent* means: the read succeeds and the data is wrong.

| Cause | What you see | Our fault |
|---|---|---|
| Bit rot | a flipped bit | `bit_flip` |
| Lost write | old content or zeros | `zero_block` |
| Misdirected write | a block with foreign content | `garbage_block` |
| Interrupted copy or file system bug | the end is missing | `truncate` |
| Memory error or bug before writing | plausible but wrong value | `replace_value` |

Disks have internal checksums and correct most errors. But data passes a cable, a controller, firmware, a driver, a file
system and memory. Each can damage it outside the part the disk protects. This is the *end-to-end argument*: only the
application can check the complete path.

## The study behind this project

Ganesan et al., *Redundancy Does Not Imply Fault Tolerance* (USENIX FAST 2017), damaged single file system blocks under
eight distributed storage systems, Cassandra 3.7 among them. Redundancy was often not used to recover from the damage, and
sometimes spread it. For Cassandra they reported that checksums exist only as a side effect of compression, and that read
repair can choose the corrupt value. Nine years later both were still true for uncompressed tables.

**Our contribution is not the discovery.** It is a reproduction on current code, a fix, tests and measurements.

## In this project

`integritycore/faults.py`. Two design decisions:

- Every fault is **reversible** (`Fault.undo`), so one cluster can be used for many faults.
- It refuses to touch a file unless a parent directory contains a marker file created by our cluster code. A typing mistake
  cannot damage a real database.

## Questions

1. Why is a changed digit in a value worse than a zeroed block?
2. ZFS has checksums. Is Cassandra on ZFS safe?
3. Why is it honest to simulate corruption by editing files?

## Exercise

Look at `evidence/runs/original-random-faults-off-1.json`. For each kind of fault, count the rounds with
`reads.wrong > 0`, `missing > 0` and `failed > 0`. Which kind is most often silent?

<details><summary>Answers</summary>

1. A zeroed block usually breaks the structure of the file, so the parser fails. A changed digit is structurally perfect.
2. Safer: corruption on disk is found below Cassandra. Damage above the file system, for example in memory, is not.
3. The database only sees bytes. It cannot tell why they are wrong. What we do not simulate is *how often* each cause
   occurs, so the project makes no statement about real-world frequency.

Exercise: garbage blocks (10 of 10) and bit flips (9 of 10; one had no effect) are silent. Zeroed blocks and truncation always
failed, because they break the structure. Over five seeds: 99 of 100 against 0 of 100.
</details>
