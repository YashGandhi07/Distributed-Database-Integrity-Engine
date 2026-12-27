# Performance results

**Summary:** verification makes small uncompressed reads more expensive, and nothing else measurably. With the original 64 KiB
chunks a cached read costs 23% more CPU. With the 16 KiB chunks of the second commit it is 8%.

## Results

Single node, uncompressed table with a 235 MB data file, 500-byte values, uniform random point reads, 16 client threads. Five
rounds, each on a new node, order of builds alternating. Median, with minimum and maximum in brackets.

### Data in the page cache

| | Original | Patched, 64 KiB | Patched, 16 KiB |
|---|---|---|---|
| **CPU per read, µs** | 70.1 (69.3–72.7) | 85.9 (83.7–86.5), **+23%** | 75.4 (74.1–77.1), **+8%** |
| Reads per second | 37,970 (36,860–38,430) | 37,410 (34,190–38,800) | 37,390 (36,110–38,920) |
| Latency p50 / p95 / p99, ms | 0.4 / 0.7 / 0.8 | 0.4 / 0.7 / 0.8 | 0.4 / 0.7 / 0.8 |
| Writes per second | 37,630 | 38,370 | 38,640 |
| CPU per write, µs | 89.8 | 89.9 | 88.7 |
| Compaction, CPU seconds | 2.72 (2.61–2.84) | 2.68 (2.38–2.71) | 2.75 (2.67–3.05) |
| Memory of the process, MB | 2,425 | 2,423 | 2,426 |

### Data read from disk

The data file is dropped from the page cache every 25 ms during the measurement.

| | Original | Patched, 64 KiB | Patched, 16 KiB |
|---|---|---|---|
| **Read from disk per operation, KB** | 15.9 | 56.8, **3.6 times** | 16.0 |
| CPU per read, µs | 92.0 (91.5–95.8) | 107.2 (103.9–108.6), +17% | 95.3 (94.4–98.5), +4% |
| Reads per second | 36,100 (35,430–36,510) | 33,560 (33,250–34,020), **−7%** | 35,300 (34,280–36,170), −2% |
| Latency p50 / p95 / p99, ms | 0.4 / 0.7 / 1.0 | 0.4 / 0.8 / 1.1 | 0.4 / 0.7 / 1.0 |

## How to read this

- **Throughput with cached data is limited by the load generator**, which shares the machine. The equal numbers do *not* show
  that verification is free. CPU per read is the reliable measure: a server at its CPU limit would lose about that share.
- Ranges of CPU per read do not overlap between the original and the 64 KiB build. For the difference of 2% in throughput the
  ranges do overlap, so it is not established.
- **On Linux the disk result is worse for the patch**, as the next section shows. macOS reads at least one page of 16 KiB, so the
  original already reads 16 KiB there. Linux has 4 KiB pages. We expected up to 4 times as much; measured was 1.8 times.
- Existing files keep 64 KiB chunks until they are rewritten (compaction or `nodetool upgradesstables -a`).
- A fast laptop SSD hides I/O cost. On network storage with a limited number of bytes per second it matters more.
- Reads of large values or partitions gain little from small chunks and lose little from verification. Not measured.
- The chunk cache was off (the default). With it, a chunk is verified once per load. Not measured.

## On Linux, and compared with the workarounds

There was always a way out: `NoopCompressor` stores data uncompressed but in the compressed format, whose checksums are verified.
So the question is not only what the patch costs, but whether it is better than that. Linux on arm64 with 4 KiB pages, in Docker on
the same machine; five rounds, new node each; median, with minimum and maximum in brackets.

**Data read from disk**

| Table | Build | Read per operation, KB | CPU per read, µs | Reads per second | p50 / p95 / p99, ms |
|---|---|---|---|---|---|
| uncompressed, **unprotected** | original | 9.7 | 79.4 (78.2–91.2) | 39,210 (34,530–39,920) | 0.4 / 0.7 / 1.1 |
| uncompressed | patched | 17.3, **1.8 times** | 86.0 (83.7–93.3), +8% | 38,370 (36,690–39,640) | 0.4 / 0.7 / 1.2 |
| `NoopCompressor` | original | 21.8 | 88.4 (81.2–92.6) | 38,360 (36,140–42,330) | 0.4 / 0.7 / 1.3 |
| `LZ4Compressor`, the default | original | 21.6 | 86.0 (82.3–88.9) | 37,720 (37,300–41,910) | 0.4 / 0.7 / 1.2 |

**Data in the page cache**

| Table | Build | CPU per read, µs | Reads per second | p50 / p95 / p99, ms |
|---|---|---|---|---|
| uncompressed, **unprotected** | original | 44.1 (42.4–51.2) | 69,670 (60,170–71,830) | 0.2 / 0.4 / 0.6 |
| uncompressed | patched | 46.3 (45.3–50.2), +5% | 66,600 (62,690–71,400) | 0.2 / 0.4 / 0.6 |
| `NoopCompressor` | original | 48.4 (47.7–50.7) | 65,630 (64,890–67,580) | 0.2 / 0.4 / 0.6 |
| `LZ4Compressor` | original | 47.8 (46.9–50.6) | 66,690 (65,130–68,060) | 0.2 / 0.4 / 0.6 |

Memory of the process was 2.65 to 2.66 GB for all, writes 61,000 to 66,000 per second, a major compaction 3.7 to 3.8 seconds, all without a
difference beyond the ranges. The patched build was measured with compressed tables, too: no difference, as expected, since the patch doesn't
touch them. The random values used here do not compress, so LZ4 has no advantage in space.

What this says:

- Only the bytes read per operation differ clearly; the ranges of CPU and throughput overlap between all rows. Containers add noise.
- This is the second Linux run, with CPU time read exactly. The first counted whole seconds and gave +12% from disk and +8% cached; bytes read
  were the same. Its records are kept as `bench-linux-*.json`.
- **The patch makes an uncompressed table about as expensive as `NoopCompressor`**, with a fifth fewer bytes read. It is not a
  faster way to get verified reads worth switching for.
- So whoever creates a new table does not need the patch: compression, which is the default, already protects it. The patch is for
  tables that *are* uncompressed. They are protected after the upgrade, including files that already exist, without anybody having
  to know about the problem, change the schema and rewrite the data.
- Files written before the patch have 64 KiB chunks and were not measured on Linux. On macOS they read 57 KB per operation.

## Detection

| | Original | Patched |
|---|---|---|
| Random faults which gave wrong or missing data (5 seeds, 200 faults) | 99 | 0 |
| Reads that failed on intact data, before all faults and after undoing them | 0 of 30,000 | 0 of 30,000 |

False alarms were also absent in the healthy phases of all other experiments. One kind is known: files whose `CRC.db` was
written wrongly by scrub in earlier versions ([limitations](learning/17-known-limitations.md)).

Recovery took 12 to 13 seconds for one node of a tiny table, nearly all of it for restarting the process. It says nothing about
real data sizes.

## Method

Apple M5, 10 cores, 16 GB, macOS (Darwin 25.6), OpenJDK 17.0.20.1, heap 2 GB, `cassandra-stress` in user mode. Per round:
insert 600,000 operations, flush, major compaction, warm-up of 15 s (disk run: 10 s), then 20 s measured. CPU time and disk bytes
come from the operating system, for the server process only. Data: `evidence/runs/bench-cached.json`, `bench-disk.json`.

```sh
B="--build original=upstream/cassandra --build patched-64k=upstream/cassandra-patched --build patched-16k=upstream/cassandra-patched16"
integritycore bench $B --rounds 5 --rows 600000 --warmup 15 --seconds 20
integritycore bench $B --rounds 5 --rows 600000 --warmup 10 --seconds 20 --evict-ms 25
```

Linux: `linux/run.sh sh runs/bench.sh` (first copy `linux/bench.sh` there), measured for 15 s after a warm-up of 10 s; data in `evidence/linux/bench2-linux-*.json`, 60 measurements.

A first run with compressed tables as a control was stopped after seven measurements to add the 16 KiB build
(`bench-pilot.json`). It showed the same difference for uncompressed tables and none for LZ4.
