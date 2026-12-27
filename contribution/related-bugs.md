# Bugs found on the way

All exist in unmodified trunk `c2432d3e5ce6`.

| | Bug | Compressed tables too | State |
|---|---|---|---|
| 1 | `RandomAccessReader.reBufferAt` keeps a released `BufferHolder` if the next `rebuffer` throws, and `close` releases it again. With the chunk cache enabled this frees a chunk that is still in the cache; later reads of it never return. Test: `SilentCorruptionTest.failedReadDoesNotFreeCachedChunk` | yes | fixed in the patch |
| 2 | `AbstractSSTableIterator` throws a `NullPointerException` in its error handler if the first chunk is corrupt. The `CorruptSSTableException` is lost and the disk failure policy is not applied | yes | fixed in the patch |
| 3 | `ChecksummedSequentialWriter.resetAndTruncate` does not rewind `CRC.db`. After scrub skips a row whose beginning was already flushed, checksums do not match intact data | no | `CRC.db` fixed in the patch |
| 4 | The same for the running CRC in `Digest.crc32` | yes: `CompressedSequentialWriterTest` fails for every compressor once it checks the digest | fixed in the third commit. `nodetool verify -e` reported such files as corrupt although they were intact |
| 5 | `nodetool scrub` skips SSTables marked suspect (`ColumnFamilyStore.withAllSSTables`), so it does not repair a file in which a read has found corruption, yet reports success | yes | fixed in the fourth commit, separately, because it changes what an operator sees |
| 6 | With the `bti` format, a point read that finds a corrupt partition header does not mark the SSTable suspect (`BtiTableReader` catches only `IOException` there); `big` does | not tested | **not fixed**. The read fails as it should |

1, 2, 4 and 5 are independent of the checksum change and could be proposed first, as small patches.
