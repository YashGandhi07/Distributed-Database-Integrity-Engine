import tempfile
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from integritycore import sstable
from tests.conftest import CHUNK, write_compressed, write_uncompressed

contents = st.tuples(st.binary(min_size=1, max_size=64), st.integers(1, 3 * CHUNK)).map(lambda t: (t[0] * (t[1] // len(t[0]) + 1))[:t[1]])


@settings(max_examples=60, deadline=None)
@given(contents)
def test_intact_file_is_accepted(content):
    with tempfile.TemporaryDirectory() as d:
        assert sstable.verify(write_uncompressed(Path(d), content)).ok


@settings(max_examples=150, deadline=None)
@given(contents, st.data())
def test_every_bit_flip_is_found_in_its_chunk(content, data):
    bit = data.draw(st.integers(0, len(content) * 8 - 1))
    with tempfile.TemporaryDirectory() as d:
        path = write_uncompressed(Path(d), content)
        damaged = bytearray(content)
        damaged[bit // 8] ^= 1 << (bit % 8)
        path.write_bytes(damaged)
        report = sstable.verify(path)
        assert report.bad_chunks == [bit // 8 // CHUNK * CHUNK]
        assert report.digest_ok is False


@settings(max_examples=100, deadline=None)
@given(st.lists(st.binary(min_size=1, max_size=2000), min_size=1, max_size=8), st.data())
def test_compressed(chunks, data):
    with tempfile.TemporaryDirectory() as d:
        path = write_compressed(Path(d), chunks)
        assert sstable.verify(path).ok
        content = bytearray(path.read_bytes())
        content[data.draw(st.integers(0, len(content) - 1))] ^= 1
        path.write_bytes(content)
        assert len(sstable.verify(path).bad_chunks) == 1


def test_truncated_file(tmp_path):
    path = write_uncompressed(tmp_path, b"a" * (2 * CHUNK))
    path.write_bytes(b"a" * CHUNK)
    report = sstable.verify(path)
    # every remaining chunk is intact, only the digest tells that something is missing
    assert report.bad_chunks == [] and not report.ok


def test_missing_or_invalid_checksum_file_is_not_ok(tmp_path):
    path = write_uncompressed(tmp_path, b"abc")
    crc = sstable.component(path, "CRC.db")
    for broken in (b"", b"\0\0\0\0", b"\xff\xff\xff\xff"):
        crc.write_bytes(broken)
        assert not sstable.verify(path).ok
    crc.unlink()
    assert "FileNotFoundError" in sstable.verify(path).error


def test_checksums_are_rebuilt_only_if_the_digest_proves_the_data(tmp_path):
    path = write_uncompressed(tmp_path, bytes(range(256)) * 300, chunk=16384)
    crc, digest = sstable.component(path, "CRC.db"), sstable.component(path, "Digest.crc32")
    intact, content = crc.read_bytes(), path.read_bytes()
    for broken in (b"", b"\xff" * 4 + intact[4:], intact[:9]):
        crc.write_bytes(broken)
        sstable.rebuild_checksums(path)
        assert crc.read_bytes() == intact and path.read_bytes() == content
    crc.unlink()
    sstable.rebuild_checksums(path)
    assert crc.read_bytes() == intact

    crc.write_bytes(b"")
    path.write_bytes(content[:-1] + b"x")  # damaged data must never get valid checksums
    with pytest.raises(ValueError, match="damaged"):
        sstable.rebuild_checksums(path)
    path.write_bytes(content)
    digest.unlink()
    with pytest.raises(ValueError, match="nothing proves"):
        sstable.rebuild_checksums(path)
    assert crc.read_bytes() == b"" and not list(tmp_path.glob("*.tmp"))


def test_compressed_files_are_not_touched(tmp_path):
    path = write_compressed(tmp_path, [b"a" * 100])
    with pytest.raises(ValueError, match="compressed"):
        sstable.rebuild_checksums(path)
    assert not sstable.component(path, "CRC.db").exists()
