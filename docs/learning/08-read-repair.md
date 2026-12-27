# 8. Read repair

**Goal:** explain exactly how a healthy replica gets damaged by a read.

If replicas disagree during a read, Cassandra picks the newest value and writes it to the replicas that had another one.
That is *read repair*, and normally it heals the cluster.

"Newest" is decided by timestamp. What if the timestamps are **equal**? Then `Cells.resolveRegular` compares the values and
takes the **greater** one. All nodes must take the same decision without talking to each other, and "greater" is such a
rule. It says nothing about *correct*.

```mermaid
sequenceDiagram
  participant C as client
  participant N2 as coordinator
  participant N1 as node 1 (damaged)
  participant N3 as node 3
  C->>N2: SELECT balance (ALL)
  N2->>N1: read
  N2->>N3: read
  N1-->>N2: 9000000100 @t=5
  N3-->>N2: 0000000100 @t=5
  Note over N2: same timestamp, greater value wins
  N2->>N3: repair: 9000000100
  Note over N2: repairs itself too
  N2-->>C: 9000000100
```

One damaged byte on one node has become the truth on three nodes. Nobody saw an error.

## If the damaged value is smaller

Then the healthy value wins and read repair *heals* the logical value. So the outcome depends on the direction of the
damage. A test which damages values only downwards would report "Cassandra is fine". That is why the experiment has
`--greater / --no-greater`, and why both results are in the documentation.

## With the fix

Node 1 checks the chunk, finds the damage and answers with an error instead of `9000000100`. It never takes part in the
comparison. At `ALL` the read fails; nothing is written to the other nodes.

## In this project

- `CorruptionPropagationTest.java`: three nodes in one JVM.
- `integritycore run propagation`: three real processes.

| | returned wrong | damaged on nodes 1, 2, 3 |
|---|---|---|
| original | 10 of 10 | 10, 10, 10 |
| patched | 0 (error instead) | 10, 0, 0 |

## Questions

1. Why does Cassandra not simply take the majority?
2. Damage makes a *timestamp* larger. What happens in the original?
3. Is the "greater value" rule a bug?

## Exercise

Find `resolveRegular` in `src/java/org/apache/cassandra/db/rows/Cells.java` and read its comment. Then predict the result of
`propagation --no-greater` before you run it.

<details><summary>Answers</summary>

1. With two replicas in a QUORUM read there is no majority, and a value written to only one node may be the newest one.
2. The damaged cell wins against everything, including later correct writes, until the clock passes that timestamp.
3. No. It is a sound rule for concurrent writes. The error is to give it unverified input.
</details>
