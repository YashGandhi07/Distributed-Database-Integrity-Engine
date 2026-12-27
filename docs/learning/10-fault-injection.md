# 10. Fault injection

**Goal:** design a fault experiment whose result can be trusted.

Waiting for a disk to fail takes years. So we cause the failure and observe. A useful experiment has five parts:

1. **A hypothesis:** "one damaged value on one replica cannot reach another replica".
2. **A known truth:** the seed determines every correct value (`workload.py`).
3. **A controlled fault:** kind, file, offset, bytes before and after are recorded (`faults.py`).
4. **An independent judge:** our own SSTable parser (`sstable.py`), not the system under test.
5. **A control:** something that must *not* fail, otherwise the method itself could be the cause.

## Our controls

| Control | Shows |
|---|---|
| Same damage, `NoopCompressor` | Cassandra can detect it when checksums are used |
| Smaller instead of greater value | the direction matters |
| All reads before any fault and after undoing all | no false alarms, `undo` works |
| Same seed on both builds | the only difference is the patch |

## Our own mistakes

Fault experiments fail in funny ways. These happened here and are worth telling:

- **A test that was too weak.** The first chaos run on the *original* code passed. Every key was overwritten hundreds of
  times a minute, so damaged values were already obsolete. We slowed the writers and corruption appeared at once. *If the
  broken version passes your test, distrust the test.*
- **A client that hid the result.** Values were `text`. The original returned damaged bytes that were not valid UTF-8, the
  Python driver closed the connection, and it looked like a server crash. With `blob` columns they are counted as wrong.
- **A parser that hung.** `position += read(...)` in Python uses the *old* position, because the left side is evaluated
  first. The tool looped for minutes and we suspected Cassandra.

## Replay

Every run is saved with seed, parameters, commit and environment. `integritycore replay <record> --source <tree>` repeats
it. Faults and data are identical. The interleaving of concurrent requests in `chaos` is *not*: the operating system decides
it.

## Questions

1. Why is a control necessary if the experiment "obviously" works?
2. What is not reproducible in a chaos run?
3. Why does the judge share no code with Cassandra?

## Exercise

Add a fault `swap_blocks` which exchanges two 4 KiB blocks, and a unit test. Which existing test covers a new entry in
`RANDOM_FAULTS` automatically?

<details><summary>Answers</summary>

1. Without it you cannot distinguish "the system is broken" from "my tool is broken".
2. The exact timing between requests and faults.
3. A shared error would be invisible.

Exercise: `test_fault_is_detectable_reversible_and_repeatable` is parametrised over `RANDOM_FAULTS`. `Fault` stores one
offset, so you have to record the range from the first to the second block.
</details>
