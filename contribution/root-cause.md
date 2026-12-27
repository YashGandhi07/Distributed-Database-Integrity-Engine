# Root cause analysis

**Affected:** tables with `compression = {'enabled': false}`. Same code in 4.0, 4.1, 5.0, 6.0 and trunk; run and confirmed on
trunk `c2432d3e5ce6`. The original report describes 3.x. Compressed tables, the default, are not affected.

## Chain of events

1. **Write.** `ChecksummedSequentialWriter` calculates a CRC32 for each 64 KiB and stores it in `CRC.db`.
2. **Damage.** Something changes bytes in `Data.db`.
3. **Read.** `FileHandle.Builder.complete` picks `SimpleChunkReader` or `MmapRebufferer` for uncompressed files. Neither knows
   about `CRC.db`. *This is the root cause.*
4. **Resolution.** The damaged cell has its original timestamp. On equal timestamps `Cells.resolveRegular` prefers the greater
   value, right or wrong.
5. **Propagation.** Read repair writes the winner to the other replicas.
6. **Laundering.** Compaction reads through the same path and writes the damaged value with a new, valid checksum. From then
   on it cannot be detected.

Steps 4 to 6 work as designed. They are given input that should never have left step 3, so the fix belongs there.

## Why it stayed open

- Compression is on by default and verifies its chunks, so few tables are affected.
- `SSTableCorruptionDetectionTest` sizes its damage so that it always breaks the structure of the file.
- A chunk of 64 KiB was considered too expensive to read for each small read (comment on 12682, 2017). See the measurements.
- The documentation stated it as a limitation: "If compression is not enabled on the table, no checksums will be verified."

## Minimal reproduction

`SilentCorruptionTest` (one node) and `CorruptionPropagationTest` (three nodes) in the patch. By hand: create an uncompressed
table, insert a row, `nodetool flush`, change a character of the value in `Data.db`, select the row.
