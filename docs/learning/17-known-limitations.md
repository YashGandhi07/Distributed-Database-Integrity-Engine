# 17. Known limitations

**Goal:** know the limits better than any interviewer.

## Of the patch

1. **Only `Data.db`.** Index files, Bloom filters and statistics are not verified. A damaged index can still make a row appear
   to be missing.
2. **It detects, it does not correct.** Recovery needs a healthy replica and an operator.
3. **Damage before the checksum was calculated** (memory error, bug, or compaction by an earlier version) stays invisible.
   Upgrading does not find corruption that was laundered in the past.
4. **Some intact files are rejected.** Versions before the patch can write a wrong `CRC.db` when scrub skips a row. The way out
   is in `NEWS.txt`.
5. **Changing `crc_check_chance` from 0** affects only files opened afterwards.
6. **Files without `CRC.db`** are read with a warning.
7. **Missed damage** has a chance of about 2⁻³² per randomly damaged chunk. Small, not zero.
8. **Truncation at the end** is found only when the missing part is read.

## Of the evidence

1. One laptop (Apple M5), with macOS and with Linux in Docker, and small shared x86 machines at GitHub. Production is servers with other
   disks and file systems.
2. Hours, not months. One hour of soak at most, no terabytes, three nodes at most.
3. Network partitions are simulated inside one process, by dropping messages.
4. The load generator shares the machine with the server, so throughput is not that of a server.
5. Only the storage-related part of Cassandra's tests was run.
6. Uncompressed files of 4.0.21, 4.1.12 and 5.0.9 were tested. Those of 3.x were not. The patch itself was run on trunk and
   6.0; it does not apply to 5.0.
7. We say nothing about how often corruption happens in reality.

## Questions

1. After installing the patch, is a cluster free of corruption?
2. Which limitation would you work on first?
3. Why list limitations nobody asked about?

## Exercise

Limitation 1: write a plan to test it. Which file would you damage, what is the expected wrong behaviour, and how would you
detect it?

<details><summary>Answers</summary>

1. No. New damage of data files is found when read. Old, laundered damage has valid checksums.
2. There are several good answers. A run on real servers with real disks removes the most doubt; the complete CI of Cassandra comes next.
3. Someone will find them. It is better if it was you. And it shows exactly how far the claims go.
</details>
