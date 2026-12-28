"""Adds up every record: python evidence/totals.py. Verified reads were compared with the value written; benchmark reads were only counted."""
import json
from collections import Counter
from pathlib import Path


def reads(x) -> Counter:
    """All read results inside a record, however deep."""
    if isinstance(x, list):
        return sum(map(reads, x), Counter())
    if not isinstance(x, dict):
        return Counter()
    if "correct" in x and "failed" in x:
        return Counter({k: x[k] for k in ("correct", "wrong", "missing", "failed")})
    if "reads_correct" in x:  # chaos
        return Counter({"correct": x["reads_correct"], "wrong": x.get("reads_wrong", 0),
                        "failed": sum(v for k, v in x.items() if k.startswith("reads_failed"))})
    return sum(map(reads, x.values()), Counter())


def main() -> None:
    total, runs, passed, cycles, good, bench = {}, Counter(), Counter(), Counter(), Counter(), 0
    for path in sorted(Path(__file__).parent.glob("*/*.json")):
        r = json.loads(path.read_text())
        if "rounds" in r:
            bench += sum(x["result"]["read"]["partitions"] for x in r["rounds"])
            continue
        build = "patched" if "patched" in r["label"] else f"original, {r['parameters'].get('compression', 'off')}"
        total[build] = total.get(build, Counter()) + reads(r["result"])
        runs[build] += 1
        passed[build] += all(r["checks"].values())
        for c in r["result"].get("cycles", []):
            cycles[build] += 1
            a = c["reads_after_recovery"]
            good[build] += a["wrong"] + a["missing"] + a["failed"] == 0 and not c["files_failing_checksums"]
    for b in sorted(total):
        t = total[b]
        print(f"{b}: {runs[b]} runs, {passed[b]} hold every check; {sum(t.values()):,} verified reads: {t['correct']:,} correct, {t['wrong']:,} wrong, "
              f"{t['missing']:,} missing, {t['failed']:,} failed; recovered {good[b]} of {cycles[b]} cycles")
    print(f"all: {sum(sum(t.values()) for t in total.values()):,} verified reads; {bench:,.0f} benchmark reads")


if __name__ == "__main__":
    main()
