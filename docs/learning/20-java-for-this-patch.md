# 20. The Java you need for this patch

**Goal:** read every line of the patch, also if you have never worked with Java. Read this before
[lesson 12](12-source-code-walkthrough.md) if Java is new to you.

## Basics

- A **class** describes objects; `new X(...)` makes one. An **interface** is a promise of methods. `FileHandle` only knows the
  interface `ChunkReader`; which class stands behind it decides whether data is checked. That one decision is the bug and the fix.
- `extends` takes over another class. `ChecksummedSequentialWriter extends SequentialWriter` replaces `flushData()`, writes the
  checksum, and calls `super.flushData()` for the rest.
- `private final int x`: visible only here, set once. `static final`: the same for all objects, a constant.
- **Checked exceptions** (`IOException`) must be caught or declared. **Unchecked** ones (`RuntimeException`) need not.
  `CorruptSSTableException` is unchecked, so it passes through code that only expects `IOException`. That is why `bti` does not mark
  the file suspect in one place ([related bug 6](../../contribution/related-bugs.md)).

## Memory

- Objects live on the **heap**. A garbage collector frees them, and the more there are, the longer it can stop the program.
- Big, long-lived data goes **off-heap** (`Memory`, direct `ByteBuffer`). Nobody frees it for you: forget it and memory leaks, free
  it twice and you destroy what somebody else is using. The checksums of the patch are off-heap: 244 MB for 1 TB of data.
- So Cassandra counts references (`SharedCloseable`, `Ref`). `sharedCopy()` adds a user, `close()` removes one, the last one frees.

## ByteBuffer

A piece of memory with three numbers: `position`, `limit`, `capacity`.

```java
buffer.clear();               // position 0, limit = capacity: ready to be filled
channel.read(buffer, where);  // position moves forward
buffer.flip();                // limit = position, position = 0: ready to be read
```

Forgetting `flip()` is the classic mistake. `duplicate()` shares the memory but has its own three numbers; the writer uses it to
calculate checksums without disturbing the original.

## Closing safely

```java
try (RandomAccessReader reader = sstable.openDataReader()) { ... }   // closed however the block ends
```

The double release (lesson 11) happened in the gap: `reBufferAt` gave back a buffer, the next read threw, and `close()` gave the
old one back again. The fix is to forget the buffer *before* anything can fail.

## Lambdas and Optional

`digestFile.ifPresent(digest -> crcMetadata.writeFullChecksum(digest, getFile()))` reads: if there is a digest file, call this with it.

## Threads

- `synchronized` lets one thread in at a time. `volatile` makes a write visible to other threads.
- A reader and a writer share the file while compaction is still writing ("early open"). Nothing there locks; it is correct because
  the checksum is written before the length that readers are told.

## Building and testing

`ant jar` compiles. A JUnit test is a method with `@Test`; `@RunWith(Parameterized.class)` runs the class once per format.
`assertThatThrownBy(() -> read()).isInstanceOf(CorruptSSTableException.class)` expects a failure, and fails if there is none.

## Questions

1. What happens if `sharedCopy()` is called and the copy is never closed? And if it is closed twice?
2. Why does `flushData` use `buffer.duplicate()`?
3. Why can a caught `IOException` miss corruption?

## Exercise

In `ChecksummedChunkReader.readChunk`, delete the line that empties the buffer before the exception. Which test fails? If none
does, write one. Then put the line back.

<details><summary>Answers</summary>

1. A leak: the memory stays. Twice: freed too early, and another user reads memory that may hold something else.
2. Calculating a checksum moves `position`. The original must still say how much there is to write.
3. `CorruptSSTableException` is not an `IOException`; a `catch (IOException e)` lets it pass, and code meant for errors does not run.
</details>
