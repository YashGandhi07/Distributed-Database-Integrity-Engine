# 6. Checksums and CRC32

**Goal:** explain what a checksum detects, what it does not, and why CRC32 is a good choice here.

A checksum is a small number calculated from data. Store it with the data, calculate it again when reading, compare. If the
numbers differ, something changed.

A bad checksum: add all bytes. Swap two bytes and the sum is the same. CRC32 treats the data as one huge binary polynomial
and keeps the remainder of a division, so *position* matters as well.

```python
import zlib
sum(b"ab") == sum(b"ba")                 # True: not noticed
zlib.crc32(b"ab") == zlib.crc32(b"ba")   # False: noticed
```

## What CRC32 guarantees

- Every single flipped bit, and every burst of errors up to 32 bits long, is detected. Always.
- For other random damage, the chance that it is missed is about 1 in 4.3 billion (2⁻³²) per damaged chunk.

## What it does not do

- It does not say what the right data was. It detects, it cannot correct. Correction needs another replica.
- It does not protect from an attacker, who can calculate a new CRC. That needs a cryptographic hash or signature.
- It says "unchanged since the checksum was made". If the data was wrong *before*, the checksum is happily valid. Lesson 9
  shows how compaction does exactly this.

## Why not SHA-256?

Speed. Processors have instructions for CRC32, and there is no attacker in this threat model. And the CRC32s already exist
in every uncompressed SSTable, so old files are protected as well.

## In this project

- Java: `ChecksummedChunkReader.isValid` compares the CRC of the chunk just read with the stored one.
- Python: `tests/test_sstable.py::test_every_bit_flip_is_found_in_its_chunk` lets Hypothesis choose content and bit.
- Java: `ChecksummedChunkReaderTest` does the same with 2,000 random bit flips for each of two access modes.

## Questions

1. A chunk has a wrong CRC. Which bit is wrong?
2. Is a missed corruption *impossible* with this fix?
3. Why is the CRC of the file, and not of the row, checked?

## Exercise

Write a function that finds two different 4-byte inputs with the same byte sum. Then try to find a single bit flip in a
random 64 KiB buffer that CRC32 misses.

<details><summary>Answers</summary>

1. Unknown. Only "somewhere in this chunk, or in the stored CRC itself".
2. No, it is very improbable (2⁻³² for random damage larger than 32 bits). Always say this in an interview.
3. The existing files have one CRC per 64 KiB chunk. A CRC per row would be a new file format (lesson 13).

Exercise: the second part cannot succeed; CRC32 detects every single-bit error.
</details>
