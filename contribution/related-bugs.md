# Bugs found on the way

All exist in unmodified trunk `c2432d3e5ce6`.

| | Bug | Compressed tables too | State |
|---|---|---|---|
| 1 | `RandomAccessReader.reBufferAt` keeps a released `BufferHolder` if the next `rebuffer` throws, and `close` releases it again. With the chunk cache enabled this frees a chunk that is still in the cache; later reads of it never return. Test: `SilentCorruptionTest.failedReadDoesNotFreeCachedChunk` | yes | fixed in the patch |
| 2 | `AbstractSSTableIterator` throws a `NullPointerException` in its error handler if the first chunk is corrupt. The `CorruptSSTableException` is lost and the disk failure policy is not applied | yes | fixed in the patch |
| 3 | `ChecksummedSequentialWriter.resetAndTruncate` does not rewind `CRC.db`. After scrub skips a row whose beginning was already flushed, checksums do not match intact data | no | `CRC.db` fixed in the patch |
| 4 | The same for the running CRC in `Digest.crc32` | yes: `CompressedSequentialWriterTest` fails for every compressor once it checks the digest | fixed in the third commit. `nodetool verify -e` reported such files as corrupt although they were intact |
| 5 | `nodetool scrub` skips SSTables marked suspect (`ColumnFamilyStore.withAllSSTables`), so it does not repair a file in which a read has found corruption, yet reports success | yes | fixed in the fourth commit, separately, because it changes what an operator sees |
| 6 | With the `bti` format, a point read that finds a corrupt partition header does not mark the SSTable suspect (`BtiTableReader` catches only `IOException` there); `big` does | yes | fixed in `startup-and-suspect.patch`, second commit; `BtiTableReaderTest` has a test that fails without it |
| 7 | If the process dies while a table of `system_schema` is compacted, its transaction log without `COMMIT` stays: `Startup.scrubDataDirectories` cleans the distributed keyspaces and `StartupChecks` only `system`. The next start works, the next compaction deletes the files the log names, and the start after that is refused: `inconsistent disk state for transaction`. Reproduced on the original by placing such a log. Way out: delete the files under `ADD` and the log | not about checksums | fixed in `startup-and-suspect.patch`, first commit; `StartupChecksTest` has a test that fails without it, and `python contribution/reproduce-startup.py TREE` shows it on a real node: the original refuses its second start, the fixed build starts. Found by the soak test on x86. `disk_failure_policy: stop` ends the process on corruption during a start, so it can cause this: until now with compressed tables, with the patch also with uncompressed ones |

6 and 7 are not part of the checksum patch: `startup-and-suspect.patch` applies to trunk with or without it. On `cassandra-6.0` the test needs adapting.

1, 2, 4 and 5 are independent of the checksum change and could be proposed first, as small patches.
