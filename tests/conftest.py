import struct
import zlib
from pathlib import Path

import pytest

from integritycore.faults import MARKER

CHUNK = 65536


def write_uncompressed(directory: Path, content: bytes, chunk: int = CHUNK) -> Path:
    """The components of an uncompressed SSTable which matter for integrity, as Cassandra writes them."""
    data = directory / "pa-1-big-Data.db"
    data.write_bytes(content)
    crcs = [zlib.crc32(content[i:i + chunk]) for i in range(0, len(content), chunk)]
    (directory / "pa-1-big-CRC.db").write_bytes(struct.pack(f">i{len(crcs)}I", chunk, *crcs))
    (directory / "pa-1-big-Digest.crc32").write_text(str(zlib.crc32(content)))
    return data


def write_compressed(directory: Path, chunks: list[bytes]) -> Path:
    """Chunks as stored on disk; what the compressor made of the content does not matter for the checksums."""
    data, body, offsets = directory / "pa-2-big-Data.db", b"", []
    for c in chunks:
        offsets.append(len(body))
        body += c + zlib.crc32(c).to_bytes(4, "big")
    data.write_bytes(body)
    name = b"NoopCompressor"
    option = struct.pack(">H", 1) + b"a" + struct.pack(">H", 2) + b"bc"
    info = struct.pack(">H", len(name)) + name + struct.pack(">i", 1) + option
    info += struct.pack(">iiqi", 16384, 2**31 - 1, sum(map(len, chunks)), len(offsets)) + struct.pack(f">{len(offsets)}q", *offsets)
    (directory / "pa-2-big-CompressionInfo.db").write_bytes(info)
    (directory / "pa-2-big-Digest.crc32").write_text(str(zlib.crc32(body)))
    return data


@pytest.fixture
def cluster_dir(tmp_path):
    (tmp_path / MARKER).touch()
    return tmp_path
