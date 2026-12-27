# 18. Open-source contribution workflow

**Goal:** know how a change gets into Apache Cassandra, and what is prepared here.

> Nothing of this project has been submitted. That is your decision.

1. **Issue.** Discussion happens in JIRA. CASSANDRA-12682 exists; comment there before sending code, because this patch
   changes a default behaviour. A maintainer may prefer another design.
2. **Branch.** A bug fix usually starts at the oldest supported branch and is merged upwards. Our patch is made for trunk.
   A change that can make reads fail after an upgrade is likely to be wanted only in trunk; ask.
3. **Patch.** Code, tests, `CHANGES.txt`, `NEWS.txt` for operators, documentation. Run `ant checkstyle checkstyle-test`.
4. **CI.** Committers can run the full suite. We ran the storage part only.
5. **Review.** Commit messages end with `patch by X; reviewed by Y for CASSANDRA-Z`.
6. **Licence.** Contributions are under Apache License 2.0. New files carry the ASF header. Larger contributions may need a
   signed ICLA.

## Using AI honestly

The Apache Software Foundation's guidance on generative tooling allows it if the output can be licensed under the project's
terms, and recommends disclosing it in the commit message with a trailer; Cassandra's `AGENTS.md` asks for `Assisted-by:`. Our commit does. You are the author who
answers for it, so you must be able to explain each line. That is what these lessons are for.

## Questions

1. Why ask before sending a finished patch?
2. What belongs in `NEWS.txt` but not in `CHANGES.txt`?
3. A reviewer says: "this doubles the I/O of my workload". What do you answer?

## Exercise

Read [`contribution/`](../../contribution/) as if you were a reviewer who has never heard of the problem. Write down three
questions. Answer them from the measurements, or admit that we do not know.

<details><summary>Answers</summary>

1. Reviewers may know a reason or a better design; it saves both sides time, and shows respect.
2. What an operator must know or do when upgrading.
3. Agree that it can happen, show the measurements, name the alternatives (compression, `crc_check_chance`, smaller chunks)
   and ask about the workload. Do not argue that it is impossible.
</details>
