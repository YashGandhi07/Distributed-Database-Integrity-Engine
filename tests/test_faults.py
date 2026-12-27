import random

import pytest
from hypothesis import given
from hypothesis import strategies as st

from integritycore import faults, sstable
from integritycore.workload import Dataset
from tests.conftest import write_uncompressed


def test_refuses_files_outside_a_test_cluster(tmp_path):
    path = write_uncompressed(tmp_path, b"production data")
    for inject in faults.RANDOM_FAULTS.values():
        with pytest.raises(faults.UnsafeTarget):
            inject(path, random.Random(1))
    assert path.read_bytes() == b"production data"


@pytest.mark.parametrize("kind", faults.RANDOM_FAULTS)
def test_fault_is_detectable_reversible_and_repeatable(cluster_dir, kind):
    content = random.Random(0).randbytes(200_000)
    path = write_uncompressed(cluster_dir, content)
    for seed in range(20):
        fault = faults.RANDOM_FAULTS[kind](path, random.Random(seed))
        damaged = path.read_bytes()
        assert damaged != content and not sstable.verify(path).ok
        fault.undo()
        assert path.read_bytes() == content
        assert faults.RANDOM_FAULTS[kind](path, random.Random(seed)) == fault
        fault.undo()


def test_replace_value(cluster_dir):
    path = write_uncompressed(cluster_dir, b"..good..")
    assert faults.replace_value(path, b"none", b"evil") is None
    assert faults.replace_value(path, b"good", b"evil").offset == 2
    assert path.read_bytes() == b"..evil.."
    with pytest.raises(ValueError):
        faults.replace_value(path, b"evil", b"longer")


@given(st.integers(0, 2**31), st.integers(0, 10**6), st.integers(0, 9999))
def test_corrupt_values_sort_as_requested(seed, key, generation):
    data = Dataset(seed, 1)
    value = data.value(key, generation)
    assert len(value) == data.value_size == len(data.corrupt(key, True, generation))
    assert data.corrupt(key, False, generation) < value < data.corrupt(key, True, generation)
    assert value == Dataset(seed, 1).value(key, generation) != data.value(key, generation + 1)
