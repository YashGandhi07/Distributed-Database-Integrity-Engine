import json

import pytest

from integritycore import cli, experiments, report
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
    assert not all(experiments.verdict("chaos", {"counts": {"reads_wrong": 1, "reads_correct": 9, "writes_ok": 1}}).values())


def test_a_run_that_served_nothing_does_not_pass():
    assert not all(experiments.verdict("chaos", {"counts": {}}).values())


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
