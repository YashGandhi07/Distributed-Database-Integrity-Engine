# 9. Compaction

**Goal:** understand how compaction can hide corruption for ever.

SSTables accumulate, so Cassandra regularly merges several into one and deletes the old ones. For every cell the newest
version is kept.

Now think of lesson 6: a checksum says "unchanged since it was made".

```mermaid
flowchart LR
  A["old SSTable<br/>value damaged<br/>CRC says: BAD"] -- "read without checking" --> B[compaction]
  B -- "writes, calculates new CRC" --> C["new SSTable<br/>value damaged<br/>CRC says: GOOD"]
  A -. deleted .-> X((gone))
```

Before compaction, `nodetool verify` could still find the damage. Afterwards nothing can: data and checksum agree. We call
this *laundering*, like money whose origin can no longer be traced.

## With the fix

Compaction reads through the same `FileHandle` as normal reads, so it now fails with `CorruptSSTableException`. The damaged
file stays where it is, still detectable, and is marked *suspect*, which excludes it from later automatic compactions.

## The price

A file that cannot be compacted stays until somebody repairs it. That is better than laundering but needs attention, so
operators should alert on the exception.

## In this project

`integritycore run compaction`: with 10 damaged values, the original leaves 10 hidden behind valid checksums, the patched
build 0. The check uses our own parser (`experiments.inspect`), not Cassandra.

## A trap we found

`nodetool scrub`, the tool for damaged files, **skips suspect files** and reports success ("No sstables to SCRUB" is only in
the server log). So after a read has noticed the damage, only the offline `sstablescrub` works in the original, for compressed tables
too. The fourth commit of the patch lets scrub take suspect files. The `recovery` experiment shows it (`failing_after_online_scrub`).

## Questions

1. Why does a new checksum not prove that data is correct?
2. Could compaction skip only the damaged chunk and continue?
3. Why keep a damaged file at all?

## Exercise

In `evidence/runs/`, open the `compaction` records of both builds and compare `disks_before` with `disks`.

<details><summary>Answers</summary>

1. It was calculated from data that was already damaged.
2. Technically yes, but it would silently lose rows, perhaps also deletions, so old data could reappear. Dropping data must
   be an explicit decision: `sstablescrub --skip-corrupted` and then repair.
3. Its other chunks are good, and it shows that something is wrong.
</details>
