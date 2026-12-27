# 5. SSTables

**Goal:** know the files of an SSTable and how a value is found in them.

An SSTable (*sorted string table*) is a group of files:

| File | Content |
|---|---|
| `Data.db` | the rows, sorted by token |
| `Index.db` / `Partitions.db`, `Rows.db` | where each partition starts (`big` / `bti` format) |
| `Filter.db` | Bloom filter: "this key is certainly not here" |
| `CompressionInfo.db` | *only compressed*: where each compressed chunk starts |
| **`CRC.db`** | *only uncompressed*: one checksum per 64 KiB of `Data.db` |
| `Digest.crc32` | one checksum of the whole `Data.db` |
| `Statistics.db`, `TOC.txt`, `Summary.db` | metadata |

`CRC.db` is as simple as a file can be:

```
+-----------+--------------+--------------+--------------+----
| chunk size| CRC chunk 0  | CRC chunk 1  | CRC chunk 2  | ...      big-endian, 4 bytes each
| 00010000  |              |              |              |
+-----------+--------------+--------------+--------------+----
```

So the checksum of the byte at position `p` is entry `p / 65536`. No search is needed.

## Compressed and uncompressed

A compressed file consists of compressed chunks, each followed by its own CRC. The reader must load a whole chunk to
decompress it, so checking it is natural. An uncompressed reader can jump to any byte. That freedom is why nobody checked:
to verify one byte you need the whole chunk.

## In this project

`integritycore/sstable.py` parses these files in about 100 lines of Python and shares no code with Cassandra. If the patch
had an error in its checksum logic, using Cassandra to judge it would hide the error.

## Questions

1. `Data.db` is 200,000 bytes, uncompressed. How long is `CRC.db`?
2. Why is `Digest.crc32` alone not useful for a read?
3. Which file tells you whether an SSTable is compressed?

## Exercise

Take a `CRC.db` from a cluster kept with `--keep`. Print it with `xxd`, find the chunk size, and calculate the first CRC
yourself with Python's `zlib.crc32`.

<details><summary>Answers</summary>

1. 4 chunks (3 full and a partial one): 4 + 4 × 4 = 20 bytes.
2. You would have to read the whole file to check it.
3. The existence of `CompressionInfo.db`.
</details>
