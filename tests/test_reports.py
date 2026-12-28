import json
import time
from pathlib import Path

import pytest

from integritycore import bench, cli, experiments, report
from tests.conftest import write_uncompressed

READS = {"correct": 5, "wrong": 0, "missing": 0, "failed": 0, "errors": {}}


def disks(*corrupt):
    return [{"node": i + 1, "corrupt_values": c, "corrupt_values_with_valid_checksums": 0, "files_failing_checksums": []}
            for i, c in enumerate(corrupt)]


@pytest.mark.parametrize("reads, on_disk, ok", [
    ({}, (1, 0, 0), True),
    ({"failed": 3}, (1, 0, 0), True),  # an error is acceptable, a wrong answer is not
    ({"wrong": 1}, (1, 0, 0), False),
    ({"missing": 1}, (1, 0, 0), False),
    ({}, (1, 0, 1), False)])
def test_propagation_verdict(reads, on_disk, ok):
    result = {"faults": [], "reads": READS | reads, "disks": disks(*on_disk)}
    assert all(experiments.verdict("propagation", result).values()) is ok


def test_wrong_chaos_read_violates():
    assert not all(experiments.verdict("chaos", {"counts": {"reads_wrong": 1, "reads_correct": 9, "writes_ok": 1}, "events": []}).values())


def test_chaos_without_damage_proves_nothing():
    served = {"reads_correct": 9, "writes_ok": 1}
    assert all(experiments.verdict("chaos", {"counts": served, "events": [{"action": "corrupt"}]}).values())
    assert not all(experiments.verdict("chaos", {"counts": served, "events": [{"action": "restart"}]}).values())


def test_a_run_that_served_nothing_does_not_pass():
    assert not all(experiments.verdict("chaos", {"counts": {}, "events": []}).values())


def test_records_are_never_overwritten(tmp_path):
    run = {"label": "x", "experiment": "propagation", "parameters": {"seed": 1, "compression": "off"}, "checks": {"c": False},
           "result": {"faults": [], "reads": READS, "disks": disks(1, 0, 0)}}
    paths = {report.save(run, tmp_path) for _ in range(3)}
    assert len(paths) == 3 and all(json.loads(p.read_text()) == run for p in paths)
    assert "VIOLATED: c" in report.markdown([run])


def test_verify_exit_status(tmp_path, capsys):
    path = write_uncompressed(tmp_path, b"x" * 1000)
    assert cli.main(["verify", str(tmp_path)]) == 0
    path.write_bytes(b"y" + b"x" * 999)
    assert cli.main(["verify", str(tmp_path)]) == 1
    assert "CORRUPT" in capsys.readouterr().out


def test_unbuilt_source_is_reported(tmp_path):
    assert cli.main(["run", "compaction", "--source", str(tmp_path), "--out", str(tmp_path)]) == 2


def test_report_of_the_committed_evidence(capsys):
    records = sorted(map(str, Path("evidence/runs").glob("*.json")))
    assert cli.main(["report", *records]) == 0
    output = capsys.readouterr().out
    assert "| original | propagation |" in output and "| off | read | cpu_us_per_op |" in output


STRESS = """
Results:
Op rate                   :   38,805 op/s  [insert: 38,805 op/s]
Partition rate            :   38,805 pk/s  [insert: 38,805 pk/s]
Latency mean              :    0.4 ms [insert: 0.4 ms]
Latency median            :    0.3 ms [insert: 0.3 ms]
Latency 95th percentile   :    0.6 ms [insert: 0.6 ms]
Latency 99th percentile   :    0.8 ms [insert: 0.8 ms]
Total partitions          :    300,000 [insert: 300,000]
Total errors              :          0 [insert: 0]
"""


def test_parse_stress():
    assert bench.parse_stress(STRESS) == {"ops_per_second": 38805, "p50_ms": .3, "p95_ms": .6, "p99_ms": .8, "partitions": 300000, "errors": 0}
    with pytest.raises(RuntimeError):
        bench.parse_stress("Latency median : 0.3 ms")


def test_usage_measures_this_process():
    import os
    before = bench.usage(os.getpid())
    end = time.process_time() + 0.3
    while time.process_time() < end:
        pass
    after = bench.usage(os.getpid())
    assert 0.2 <= after["cpu_s"] - before["cpu_s"] < 2 and after["rss_mb"] > 5


def test_the_benchmark_waits_until_replaced_files_are_gone():
    seen = iter([["old", "new"], ["new"]])
    assert bench._only(lambda: next(seen)) == "new"
    with pytest.raises(RuntimeError, match="found 2"):
        bench._only(lambda: ["a", "b"], seconds=0)


def test_only_unfinished_transactions_are_cleared(tmp_path):
    table = tmp_path / "types-1"
    table.mkdir()
    for name in ("pa-1-big-Data.db", "pa-10-big-Data.db", "pa-2-big-Data.db"):
        (table / name).touch()
    (table / "pa_txn_compaction_a.log").write_text(f"ADD:[{table}/pa-1-big-,0,8][1]\nREMOVE:[{table}/pa-2-big-,5,8][2]\n")
    (table / "pa_txn_compaction_b.log").write_text(f"ADD:[{table}/pa-10-big-,0,8][1]\nCOMMIT:[,0,0][2]\n")
    assert experiments.clear_unfinished_transactions(tmp_path) == 1
    assert {f.name for f in table.iterdir()} == {"pa-10-big-Data.db", "pa-2-big-Data.db", "pa_txn_compaction_b.log"}


def test_startup_is_judged_by_the_intact_node_and_by_wrong_reads():
    def case(started=True, wrong=0):
        reads = {"correct": 5 - wrong, "wrong": wrong, "missing": 0, "failed": 0}
        return {"damaged": "x", "started": started} | ({"reads": reads} if started else {})
    assert all(experiments.verdict("startup", {"cases": [case(), case(started=False)]}).values())
    assert not all(experiments.verdict("startup", {"cases": [case(), case(wrong=1)]}).values())
    assert "refuses to start" in report._startup({"cases": [case(started=False)]})
