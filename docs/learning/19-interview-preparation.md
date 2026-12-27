# 19. Technical interview preparation

**Goal:** present the project in your own words and survive the follow-up questions.

## Thirty seconds

> Cassandra stores checksums for uncompressed tables, but did not check them when reading. So one damaged value on one disk
> could be returned to a client, be copied to healthy replicas by read repair, and get a valid checksum from compaction. The
> issue has been known for about ten years. I reproduced it on current code, wrote a patch that verifies the existing checksums, and built a
> tool which damages real clusters and proves the difference. In my experiments 99 of 200 random faults silently gave wrong or
> missing data before, and none after.

## Say what is true

- "I **reproduced** a known bug", not "I discovered". The credit belongs to the reporters and to Ganesan et al.
- "I **wrote a patch**", not "I fixed Cassandra". It is not submitted, reviewed or merged.
- "I worked **with an AI assistant**." Say it before you are asked, then show that you understand the result.
- Never say "zero corruption" or "production ready".

## Questions you will get

**Why is a wrong value preferred over the right one?** Equal timestamps, so the greater value wins (lesson 8).

**Why not vote?** A normal read does not ask all replicas, and voting costs several disk reads. A checksum decides locally.

**What does it cost?** Know the numbers in [performance](../04-performance.md), and their conditions.

**Why CRC32 and not SHA-256?** Accidents, not attackers; hardware support; the values already exist on disk.

**What if the checksum itself is damaged?** Then intact data is rejected. An unnecessary error is the safe side.

**How do you know your tests are good?** They fail on the original code. The judge shares no code with Cassandra. There are
controls. And one test was too weak at first: the original passed it. Tell that story (lesson 10).

**What was the hardest bug?** The buffer released twice. A read error in one request made *other* requests hang, because a
freed piece of the shared cache was still being used.

**What would you do differently?** Test on Linux from the start instead of at the end: disk reads cost 1.8 times as much there and
nothing extra on the Mac. Compare with the workaround from the first day, and measure before assuming what limits throughput.

**What are the limits?** Lesson 17. Have three ready.

## Whiteboard exercises

1. Draw the read path and mark the line where the check was missing.
2. Draw the three-replica propagation with timestamps and values.
3. Calculate the memory for the checksums of 1 TB.
4. Explain why the CRC must be written before the data when a file is opened early.

## Final test

You are ready if you can do these without notes:

- [ ] explain the bug to somebody who does not know databases, in two minutes
- [ ] find `ChecksummedChunkReader.readChunk` and explain each line
- [ ] run the propagation experiment on both builds and interpret the output
- [ ] name two disadvantages of the patch and why you accept them
- [ ] name something the project does **not** prove

<details><summary>Whiteboard answers</summary>

1. Lesson 12: the choice in `FileHandle.Builder.complete`.
2. Lesson 8.
3. 1 TB / 64 KiB × 4 bytes ≈ 61 MB (64 MiB for 1 TiB). With 16 KiB chunks four times that.
4. The flush can trigger the opening. If the CRC came later, a reader would find a chunk without a checksum and report damage
   which does not exist.
</details>
