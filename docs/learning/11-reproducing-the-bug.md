# 11. Reproducing the original bug

**Goal:** reproduce both issues yourself, at three levels.

The issues: [CASSANDRA-12682](https://issues.apache.org/jira/browse/CASSANDRA-12682) (silent corruption is not detected) and
[CASSANDRA-10154](https://issues.apache.org/jira/browse/CASSANDRA-10154). Details and status: [research](../01-research.md).

## Level 1: one node, a unit test

`test/unit/org/apache/cassandra/io/sstable/SilentCorruptionTest.java`

1. Create an uncompressed table, write `balance=0000000100`, flush.
2. Overwrite the value in `Data.db` with `balance=9000000100`.
3. Read. A correct database must throw `CorruptSSTableException`.

```sh
source env.sh && cd upstream/cassandra
icant testsome -Dtest.name=org.apache.cassandra.io.sstable.SilentCorruptionTest
```

The original fails 11 of 14 tests (7 tests, each for the `big` and the `bti` format). For example:

    Corruption was not detected, read returned: balance=9000000100

## Level 2: three nodes in one JVM

`CorruptionPropagationTest` damages node 1, reads once at `ALL` through node 2 and looks at the files of all nodes.

## Level 3: real processes

```sh
integritycore run propagation --source upstream/cassandra --label original --seed 1
```

Here nothing is simulated except the damage: real server processes, a real driver, real files.

## Why three levels?

| | speed | realism | use |
|---|---|---|---|
| unit | seconds | low | finds the exact line, runs in CI |
| in-JVM cluster | a minute | medium | proves propagation, acceptable upstream |
| processes | a minute | high | crashes, restarts, tools, performance |

## What else the reproduction uncovered

Reproducing carefully found bugs we were not looking for, which exist in the original:

1. **`NullPointerException` instead of the corruption error** when the first chunk of a file is damaged
   (`AbstractSSTableIterator`). The disk failure policy never learned about the corruption.
2. **A buffer released twice** (`RandomAccessReader`). When loading a chunk failed, the reader kept the previous, already
   released buffer and released it again when closed. With the chunk cache enabled this freed memory still in use, and
   later reads waited for ever. Compressed tables are affected as well.
3. **Wrong `CRC.db` and digest after scrub** skipped a row (`ChecksummedSequentialWriter.resetAndTruncate`), although the
   data is right. We fixed `CRC.db` first and the digest later, in a commit of its own.

## Questions

1. Why must a regression test be seen failing first?
2. Why does the test change the file directly instead of mocking a reader?
3. Why did bug 2 stay unnoticed for so long?

## Exercise

Run level 1 on both source trees. Then undo only the change in `RandomAccessReader.java` in the patched tree, rebuild, and
see which test notices it.

<details><summary>Answers</summary>

1. Otherwise you do not know that it tests anything.
2. A mock would encode our assumption about the bug. The real file tests the real path.
3. It needs the chunk cache, a corrupt chunk, and a reader that had read a good chunk before.

Exercise: `failedReadDoesNotFreeCachedChunk`, and `scrubKeepsOnlyVerifiedPartitions` through an internal assertion.
</details>
