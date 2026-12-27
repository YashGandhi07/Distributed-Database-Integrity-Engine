# 4. Replication and consistency

**Goal:** calculate which reads are guaranteed to see which writes, and see why this does not protect from corruption.

With replication factor `RF = 3` each row is stored on three nodes. The client chooses how many must answer:

| Level | Replicas asked (RF 3) | Tolerates |
|---|---|---|
| `ONE` | 1 | 2 nodes down |
| `QUORUM` | 2 | 1 node down |
| `ALL` | 3 | none |

**The rule:** if `replicas read + replicas written > RF`, the two sets share at least one node, so the read sees the write.
`QUORUM` + `QUORUM` = 4 > 3.

```mermaid
flowchart TB
  subgraph write QUORUM
    A[node 1: new] & B[node 2: new]
  end
  subgraph read QUORUM
    B2[node 2: new] & C[node 3: old]
  end
  B --- B2
  C --> X[highest timestamp wins: new]
```

## What the rule does not cover

It assumes each replica returns what it stored. It decides between *old and new*, by timestamp. Corruption changes a value
but not its timestamp, so both versions look equally new. Cassandra then needs another rule, and lesson 8 shows that this
rule can prefer the damaged one. **Reading from more replicas does not fix corruption. It can spread it.**

## In this project

Our measurement with the original code (seed 1, `CL.ALL`): 10 values damaged on one of three replicas, 10 of 10 returned
wrong, and all three replicas damaged afterwards. See `evidence/runs/original-propagation-off-1.json`.

## Questions

1. RF 5: how many nodes is `QUORUM`? How many may fail?
2. Write at `ONE`, read at `ONE`, RF 3. Can you read an old value?
3. Why does `CL.ALL` not save us?

## Exercise

Run the `propagation` experiment with `--cl ONE`, `QUORUM` and `ALL` on the original build. Which level returns the most
wrong values, and which damages the most replicas? Explain it.

<details><summary>Answers</summary>

1. 3; two may fail.
2. Yes: 1 + 1 is not greater than 3.
3. All three answers have the same timestamp. The tie is broken by the value, not by a majority.
</details>
