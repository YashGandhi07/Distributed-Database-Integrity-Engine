# Upstream contribution package

**Nothing here has been submitted.** Steps for the author, in this order:

1. Read [root-cause.md](root-cause.md) and the patch until every line is clear (lessons [12](../docs/learning/12-source-code-walkthrough.md)
   and [13](../docs/learning/13-solution-architecture.md)).
2. Ask on CASSANDRA-12682 whether the maintainers want verification by default, and in which branches.
3. Replace `<author>` in the commit message, rebase on the current trunk, build, and run the tests named below.
4. Run the complete CI, or ask a committer to. Storage tests ran here on Linux arm64, those of the change on x86-64 too.
5. Open the pull request with [pull-request.md](pull-request.md) and link it in JIRA.

| File | |
|---|---|
| `CASSANDRA-12682.patch` | the patch, four commits, for `git am` on trunk `c2432d3e5ce6` |
| `startup-and-suspect.patch` | two small independent fixes of [bugs 6 and 7](related-bugs.md), on the same trunk |
| `reproduce-startup.py` | bug 7 on a real node |
| `root-cause.md` | analysis |
| `pull-request.md` | description to paste |
| `related-bugs.md` | further bugs found on the way, which may deserve their own issues |

The commit discloses the use of an AI assistant, as the ASF guidance on generative tooling recommends. Keep that line.
