# Phase 1: research findings

Date: 2026-12-26. Source read: Apache Cassandra trunk (7.0 development) at `c2432d3e5ce6`.
This is what reading code, issues and the paper showed before anything was run. The predictions were then confirmed by
experiment, see [reliability](03-reliability.md). Notes added later are marked.

## Issue status

| Issue | Status | Assignee | Target |
|---|---|---|---|
| CASSANDRA-12682, silent corruption and propagation | Open, Urgent, since 2016 | none | 7.x |
| CASSANDRA-10154, inline checksums for uncompressed data | Open, Normal, since 2015 | none | 7.x |

Neither has an attached patch. No upstream commit or pull request naming either number was found.

## Root cause (from the code)

1. **Writing is protected.** `ChecksummedSequentialWriter` writes a CRC32 per flushed buffer (64 KiB by
   default) to `CRC.db`, and a whole-file CRC to `Digest.crc32`.
2. **Reading ignores it.** For uncompressed tables, `FileHandle` picks `SimpleChunkReader` (line 528) or
   `MmapRebufferer` (line 507). Both return disk bytes with no check. Compressed tables use
   `CompressedChunkReader`, which checks each chunk, subject to `crc_check_chance` (default 1.0).
3. **A bad value can win.** Corruption leaves the timestamp intact. When timestamps tie and neither cell
   has an expiry, `Cells.resolveRegular` (line 107) keeps the larger value. `RowIteratorMergeListener`
   then sends the winner to every replica that differs. A corrupted value that sorts higher should
   therefore overwrite healthy copies; one that sorts lower should be repaired away.
4. **Compaction should hide the evidence.** It reads through the same unchecked readers, then writes a new
   file with a fresh, valid CRC. After that even `nodetool verify` would pass.

The unchecked `readChunk` and `rebuffer` bodies are the same on 4.0, 4.1, 5.0, 6.0 and trunk.

## What is already covered (limits the claim)

- Compression is on by default, so default tables are checked. This affects tables with compression off.
- `NoopCompressor` exists as a workaround: block checksums without compression. Its Javadoc cites 12682.
  It protects only files written after a table switches to it.
- Partial streaming validates `CRC.db` (`CassandraStreamWriter` line 159).
- Whole-file streaming validates `Digest.crc32` on arrival since October 2026 (CASSANDRA-21694).
- `nodetool verify` checks the digest, only when an operator runs it.
- `SSTableCorruptionDetectionTest` uses an uncompressed table, but sizes its damage up to 2 MiB because
  otherwise the "chance for corruption to land in the middle of value is quite high".

## Prior work

- Ganesan et al., FAST 2017, reported this behaviour. We are not discovering the bug.
- 12682 comment (Jirsa, 2017): existing checksum chunks were considered too large for high request rates.
- 9264 comment (Weisberg, 2015): checking means 64 KiB reads, plus a second file until CRCs are cached.
- CASSANDRA-21613 (patch available) touches checksum error messages in `CompressedChunkReader`.

## Candidate fixes

| Option | Protects existing files | Format change | Main cost |
|---|---|---|---|
| A. Verify reads against `CRC.db` | yes | no | small reads grow to one 64 KiB chunk |
| A2. A, plus smaller CRC chunks in new files | yes | probably none | larger `CRC.db`, about 0.1% at 4 KiB |
| B. Inline checksums (10154 as written) | no | yes | new SSTable version, upgrade work |
| C. Use `NoopCompressor` when compression is off | no | no | changes meaning of a setting |

**Working recommendation: A, then A2.** `CRC.db` stores its own chunk size in its header, and the
validator and streaming code read it from there, so smaller chunks may need no format change. This is a
hypothesis to test, including against older versions.

## Open questions, and their answers (added later)

- *Can a `sync()` in the middle of a file write a short chunk?* No, data is only flushed in full buffers until the end of the
  file. The exception was `resetAndTruncate` during scrub, which left `CRC.db` wrong. Fixed in the patch.
- *Is `CRC.db` complete when an SSTable is opened early?* It was not: the checksum was written after the data, and flushing data
  triggers the opening. The patch writes the checksum first.
- *Missing or damaged `CRC.db`?* Missing: warning, reads are not verified. Damaged: the SSTable is corrupt.
- *Where can mmap reads be checked?* Nowhere safely, because a page can be loaded again after the check. Verified files use
  normal reads.
- *`disk_failure_policy: stop`?* A running node continues and the read fails. A node which is starting exits.
- *Do smaller chunks need a new format?* No. All readers use the size in the header. Files written by 4.1.12 and 5.0.9 were read
  successfully.
- Index files are out of scope, still.

## Contribution rules

- ASF guidance asks contributors to disclose AI tooling and recommends a `Generated-by:` commit token. Cassandra's own `AGENTS.md` asks for `Assisted-by:`, which the patch uses.
  Claude wrote parts of this work, so any upstream patch must say so. No Cassandra-specific rule was found.
- Because this touches performance and possibly defaults, raise the design on Jira or the dev list before
  sending a large patch.

## Sources

- https://issues.apache.org/jira/browse/CASSANDRA-12682
- https://issues.apache.org/jira/browse/CASSANDRA-10154
- https://issues.apache.org/jira/browse/CASSANDRA-9264
- https://issues.apache.org/jira/browse/CASSANDRA-21694
- https://issues.apache.org/jira/browse/CASSANDRA-21613
- https://www.usenix.org/conference/fast17/technical-sessions/presentation/ganesan (read in full; it tested Cassandra 3.7)
- https://apache.org/legal/generative-tooling.html
