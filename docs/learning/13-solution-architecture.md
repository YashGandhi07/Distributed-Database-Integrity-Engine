# 13. Solution architecture

**Goal:** defend why the solution looks as it does, and not another way.

Start with constraints. They remove most designs before you compare them:

1. Protect data which **already exists** on disk.
2. No new file format: that would mean upgrades, downgrades and years of support.
3. The same meaning as for compressed tables, so operators need not learn anything.
4. Small enough to be reviewed.

| Design | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| **Verify with the existing `CRC.db`** | ✓ | ✓ | ✓ | ✓ |
| Checksum per row inside `Data.db` | ✗ | ✗ | ✓ | ✗ |
| Treat "no compression" as `NoopCompressor` | ✗ | ✓ | ✓ | ✓ |
| Compare several replicas | ✓ | ✓ | ✗ | ✗ |

The full table and the diagram are in [architecture](../02-architecture.md).

## Two steps, two commits

1. **Correctness:** verify each chunk that is read. This is complete by itself.
2. **Cost:** new files get a checksum per 16 KiB instead of 64 KiB.

The second was only an idea at first. We wrote down "do this if measurements show the need", measured, and the CPU cost of
small reads was clearly visible. Separate commits let a maintainer take the first and discuss the second.

Why does step 2 not change the format? `CRC.db` always contained the chunk size in its first four bytes, and every reader
uses that value. A design decision from years ago made our change cheap. Leave such doors open in your own formats.

## Where should a check go?

As low as possible, so that nobody can go around it, but high enough to know the file. `ChunkReader` is that place: normal
reads, compaction, scrub and repair all go through it, and none of them had to change.

## Questions

1. Which constraint excludes checksums per row?
2. Why not check in `SSTableReader`, where the row is parsed?
3. A reviewer wants verification off by default. What are the arguments on both sides?

## Exercise

Draw the design for *per-row* checksums. List every file that would have to change, and how a node would read a mixture of
old and new files.

<details><summary>Answers</summary>

1. The second, and the first, because old files have no such checksums.
2. Damaged bytes would already have been parsed. A damaged length field can cause wild reads or huge allocations. Compaction
   has other parsing code, which would need the same check again.
3. For *off*: no surprise after an upgrade, no cost. For *on*: silent corruption is worse than an error, compressed tables
   already do it, and options nobody knows about protect nobody. It is a decision for the maintainers.
</details>
