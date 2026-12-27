# 16. Engineering trade-offs

**Goal:** state what each decision cost. Whoever says "no disadvantages" has not looked.

| Decision | Gain | Price |
|---|---|---|
| Error instead of wrong data | no silent damage | reads fail that "worked" before |
| Verify whole chunks | uses existing checksums | small reads load more data |
| 16 KiB chunks for new files | cheaper small reads, less data lost per damage | 4 times the checksums: 244 MB instead of 61 MB of memory per TB |
| On by default | everybody is protected | a cost after an upgrade nobody asked for |
| Keep checksums in memory | one disk read instead of two | memory, and a little time when opening a file |
| No mmap for verified files | the bytes checked are the bytes used | loses the benefits of mmap |
| Missing `CRC.db`: warn only | old files stay readable | those files are unprotected |
| `scrub` drops whole chunks | never keeps damaged rows | loses intact neighbours, which must come from repair |

## The central one: availability or correctness

In our experiment with `QUORUM`, the original answered all 2,000 reads, 4 of them wrong. The patched build with 64 KiB chunks
failed 359 and gave no wrong answer. Is that better?

For a bank, certainly: a failed read is retried or investigated, a wrong balance is acted on. For a counter of video views,
perhaps not. `crc_check_chance = 0` exists for that case. Our position: **the safe behaviour is the default, the fast one is
a choice somebody makes knowingly.**

## What we decided *not* to do

- **Retry on another replica after an error.** It would remove most failed `QUORUM` reads, but changes the coordinator for
  all tables. It is a separate improvement.
- **Heal automatically.** A checksum says that data is damaged, not how much more is. A person should look at the disk.
- **Hide the `nodetool scrub` fix in the main change.** It is related and real, but a change of behaviour. So it is a commit of its
  own, which a reviewer can take or refuse.

Leaving something out on purpose, and writing it down, is engineering. Leaving it out silently is a trap for the next person.

## Questions

1. Memory for 10 TB of uncompressed data per node with 16 KiB chunks?
2. When would you set `crc_check_chance = 0.1`?
3. Why is "it could be slow" not a sufficient reason against a check?

## Exercise

Choose one row of the first table and argue *against* our decision in five sentences. Then answer yourself.

<details><summary>Answers</summary>

1. 10 TB / 16 KiB × 4 bytes ≈ 2.4 GB. That is a lot, and a reason to make the size configurable. For comparison, metadata of
   compressed tables with 16 KiB chunks takes 8 bytes per chunk.
2. When the cost matters and you want to *notice* a bad disk, but can accept that some damaged data is returned first.
3. Because "slow" is a number. Measure it (lesson 15), then decide.
</details>
