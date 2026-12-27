# 2. Distributed systems

**Goal:** understand why data is copied to several machines, and what new problems this creates.

One machine will fail some day. So we keep copies (*replicas*) on several. Now three things can go wrong which do not
exist on one machine:

- **Partial failure.** One node is dead and the others are fine.
- **Partition.** Nodes are alive but cannot talk to each other. From outside this looks the same as a dead or slow node.
- **Disagreement.** Replicas have different values, because one missed a write.

```mermaid
flowchart LR
  C[client] --> N1[node 1<br/>coordinator]
  N1 --> N2[node 2]
  N1 -. "no answer: dead, slow or cut off?" .-> N3[node 3]
```

The *CAP theorem* says: during a partition you must choose between answering (availability) and guaranteeing the latest
answer (consistency). Cassandra lets the client choose for each request (lesson 4).

## Crash faults and wrong-answer faults

Most distributed databases assume a node either answers correctly or does not answer. Silent corruption breaks this
assumption: the node answers quickly, politely and **wrong**. Its peers have no reason to doubt it.

The fix in this project can be described in one sentence: *turn a wrong answer into no answer*, because no answer is a
failure the system was built to handle.

## In this project

`integritycore/cluster.py` runs real processes and can fail them:

| Method | Real event |
|---|---|
| `stop()` | planned restart |
| `kill()` | crash (`SIGKILL`), what is only in memory is lost |
| `pause()` / `resume()` | node stops answering while its connections stay open, similar to a partition |

`pause()` is an approximation: a paused node also stops working, whereas a partitioned node continues alone.

## Questions

1. Node 3 does not answer for five seconds. Can node 1 know whether it crashed?
2. Why is a wrong answer harder to handle than a crash?
3. With three replicas, could we find a wrong answer by voting? What would it cost?

## Exercise

Read `disturb()` in `integritycore/experiments.py`. Why is node 1 never disturbed?

<details><summary>Answers</summary>

1. No. A slow network, a long pause and a crash look the same.
2. Nothing signals it, so no mechanism such as retry or failover starts.
3. Yes, if all three are read for every request and two are right. It costs three disk reads instead of one, and it does
   not work when only one replica is asked. A local checksum is much cheaper.

Exercise: node 1 coordinates all client requests of the experiment. If it died, requests would fail for a reason that has
nothing to do with what we test.
</details>
