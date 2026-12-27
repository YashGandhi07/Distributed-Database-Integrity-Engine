# 14. Testing methodology

**Goal:** explain what each kind of test adds, and what our tests do not cover.

| Kind | Where | What it adds |
|---|---|---|
| Unit | `ChecksummedChunkReaderTest` | exact behaviour: truncation, bad `CRC.db`, disabled checks, early open |
| Randomised | 2,000 random bit flips in each of two modes | positions nobody thinks of |
| Property-based | `tests/test_sstable.py` (Hypothesis) | states a law: *every* bit flip is found, in its chunk |
| Regression | `SilentCorruptionTest` | fails before, passes after, both formats |
| Distributed | `CorruptionPropagationTest`, `run propagation` | replicas and read repair |
| Fault schedule | `run chaos` | concurrency, crash, pause, restart, compaction |
| Recovery | `run recovery` | the way back to a healthy cluster |
| Existing suites | Cassandra's storage tests | nothing else broke |

## The oracle problem

How do you know an answer is right while others are writing? In `chaos` each key has one writer, which counts versions. A
read may return any version between the last one *acknowledged* before it started and the last one *attempted* when it
ended:

```
acked before read = 3        attempted after read = 5
          |------ allowed: 3, 4, 5 ------|
older: stale      anything else: wrong
```

A failed write is still "attempted": it may have reached some replicas.

## Failures caused by the test environment

We ran four copies of the suite in parallel to save time. Classes using Byteman failed at random, and others because a port
was in use. We did not ignore them: every failing class was run again alone, on both builds. Only classes that failed alone
on the patched build count as effects of the patch. There were four, all of them tests which damage an uncompressed file and
expect a *parser* to notice. Now the checksum notices first. They set `crc_check_chance = 0` where they test the parser.

## Questions

1. The original passes your new test. What does this tell you?
2. Why is it not wrong if `chaos` returns version 5 although only 3 was acknowledged?
3. Changing existing tests is suspicious. How do you justify it to a reviewer?

## Exercise

Write a property test for `Fault.undo`: any sequence of faults, undone in reverse order, restores the file.

<details><summary>Answers</summary>

1. The test does not test the fix.
2. The write was sent. It may be stored on a replica before its acknowledgement arrives.
3. Name each one, show that its assumption was "corruption reaches the parser", and show that the original purpose is still
   tested with checks disabled.
</details>
