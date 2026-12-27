# 15. Performance benchmarking

**Goal:** measure a cost honestly, and notice when a benchmark measures something else.

## Ask one question at a time

"Is the patch slow?" cannot be answered. These can: how much CPU does one small read cost, before and after? How many bytes
come from the disk? Do writes change?

## What we expected, and what we saw

A read of 500 bytes now loads and checks a whole 64 KiB chunk. So the cost must rise. The first complete comparison said:

| | original | patched |
|---|---|---|
| reads per second | 38,414 | 38,561 |

No cost at all? **A result that is too good is a reason to look closer.** Client and server share one machine, and the client
was the limit. The server simply had time left. CPU time per read showed the truth: 70 µs before, 86 µs after.

```mermaid
flowchart LR
  A[client: at its limit] -->|38,000 per second| B["server: 70 or 86 µs of CPU each<br/>not at its limit"]
```

## What made the numbers trustworthy

- **Alternating order** (ABC, CBA, ABC ...). If the laptop gets warm, all builds suffer alike.
- **A new node for each run**, so nothing carries over.
- **Five rounds, median and range.** If the ranges overlap, we do not claim a difference.
- **A quiet machine.** No tests at the same time.
- **Two extremes**: everything in the page cache, and almost nothing in it.

## Percentiles

The average hides the pain. p99 = 1 ms means one request in a hundred takes longer than that. A page that needs 100 reads will
usually hit at least one of these.

## From measurement to design

The 23% were the reason for 16 KiB chunks. The change was made *after* the measurement and measured again: 8%, and disk reads
fell from 57 KB back to 16 KB per operation. See [performance](../04-performance.md).

## Questions

1. Why does the original read 16 KB from disk to get 500 bytes?
2. Throughput changed by 2% and the ranges overlap. What do you say?
3. Which of our numbers would change most on a Linux server?

## Exercise

Run the benchmark for one build twice, labelled as two builds (`--build a=X --build b=X`). How large is the "difference" of a
build from itself? What does it tell you about small differences?

<details><summary>Answers</summary>

1. The operating system reads whole pages, and a page on this Mac is 16 KiB.
2. "We did not find a difference of throughput; it could be up to a few percent." Not "there is none".
3. Disk bytes per read, because pages there are 4 KiB. We measured it later: the original reads 9.7 KB per operation, the patched build
   17.3 KB, 1.8 times as much. On the Mac both read 16 KB, so the Mac hid a cost. `NoopCompressor` on the original reads 21.8 KB.
</details>
