"""Offline integrity checks of SSTables.

This reads the on-disk format directly and shares no code with Cassandra, so it can judge both the original and a
patched build. Only `rebuild_checksums` writes, and only `CRC.db`.
"""

from __future__ import annotations

import os
import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Report:
    data_file: str
    compressed: bool
    bad_chunks: list[int] = field(default_factory=list)  # offsets in Data.db
    digest_ok: bool | None = None  # None: there is no digest file
    error: str | None = None  # a checksum component is missing or cannot be parsed

    @property
    def ok(self) -> bool:
        return not self.bad_chunks and self.digest_ok is not False and self.error is None


def component(data_file: Path, name: str) -> Path:
    return data_file.with_name(data_file.name.removesuffix("Data.db") + name)


def data_files(table_dir: Path) -> list[Path]:
    """Live SSTables only: not those in backups or snapshots, which are subdirectories."""
    return sorted(table_dir.glob("*-Data.db"))


def verify(data_file: Path) -> Report:
    compressed = component(data_file, "CompressionInfo.db").exists()
    report = Report(str(data_file), compressed)
    try:
        report.bad_chunks = _bad_compressed(data_file) if compressed else _bad_uncompressed(data_file)
    except (OSError, struct.error, ValueError, UnicodeDecodeError) as e:
        report.error = f"{type(e).__name__}: {e}"
    digest = component(data_file, "Digest.crc32")
    if digest.exists():
        try:
            report.digest_ok = int(digest.read_text()) == _file_crc(data_file)
        except ValueError:
            report.digest_ok = False
    return report


def rebuild_checksums(data_file: Path, chunk_size: int = 16384) -> None:
    """Write CRC.db again for a stopped node that refuses to start because of it. `Digest.crc32`, a second checksum over the whole file, has to
    prove first that the data is what Cassandra wrote. Without that proof this would give damaged data valid checksums, so it refuses."""
    if component(data_file, "CompressionInfo.db").exists():
        raise ValueError("compressed: its checksums are inside the data file")
    try:
        digest = int(component(data_file, "Digest.crc32").read_text())
    except (OSError, ValueError) as e:
        raise ValueError(f"no usable Digest.crc32, so nothing proves that the data is intact ({type(e).__name__})") from e
    whole, chunks = 0, bytearray(struct.pack(">i", chunk_size))
    with data_file.open("rb") as f:
        while chunk := f.read(chunk_size):
            whole = zlib.crc32(chunk, whole)
            chunks += struct.pack(">I", zlib.crc32(chunk))
    if whole != digest:
        raise ValueError("the data doesn't match Digest.crc32: it is damaged. Restore the file from another replica or a backup")
    target = component(data_file, "CRC.db")
    new = target.with_name(target.name + ".tmp")  # Cassandra deletes a leftover .tmp by itself
    with new.open("wb") as f:
        f.write(chunks)
        f.flush()
        os.fsync(f.fileno())
    if target.exists():
        os.chown(new, target.stat().st_uid, target.stat().st_gid)
        new.chmod(target.stat().st_mode)
    new.replace(target)


def _file_crc(path: Path) -> int:
    crc = 0
    with path.open("rb") as f:
        while block := f.read(1 << 20):
            crc = zlib.crc32(block, crc)
    return crc


def _bad_uncompressed(data_file: Path) -> list[int]:
    """CRC.db is the chunk size followed by one CRC32 per chunk, all big-endian 32-bit integers."""
    crcs = component(data_file, "CRC.db").read_bytes()
    (chunk_size,) = struct.unpack_from(">i", crcs)
    if chunk_size <= 0:
        raise ValueError(f"invalid chunk size {chunk_size}")
    bad = []
    with data_file.open("rb") as f:
        index = 0
        while chunk := f.read(chunk_size):
            position = 4 + 4 * index
            if position + 4 > len(crcs) or struct.unpack_from(">I", crcs, position)[0] != zlib.crc32(chunk):
                bad.append(index * chunk_size)
            index += 1
    return bad


def _bad_compressed(data_file: Path) -> list[int]:
    """Every compressed chunk is followed by its CRC32; CompressionInfo.db lists where the chunks start."""
    offsets = _chunk_offsets(data_file)
    size = data_file.stat().st_size
    bad = []
    with data_file.open("rb") as f:
        for start, end in zip(offsets, offsets[1:] + [size], strict=True):
            f.seek(start)
            chunk = f.read(end - start)
            if len(chunk) != end - start or len(chunk) < 4 or zlib.crc32(chunk[:-4]) != int.from_bytes(chunk[-4:], "big"):
                bad.append(start)
    return bad


def _chunk_offsets(data_file: Path) -> list[int]:
    info = component(data_file, "CompressionInfo.db").read_bytes()
    position = 0

    def read(fmt: str):
        nonlocal position
        (value,) = struct.unpack_from(fmt, info, position)
        position += struct.calcsize(fmt)
        return value

    def skip_string():
        nonlocal position
        length = read(">H")  # moves the position, so this cannot be written as `position += read(">H")`
        position += length

    skip_string()  # compressor
    for _ in range(read(">i")):
        skip_string()
        skip_string()
    read(">i")  # chunk length
    if not data_file.name.startswith("m"):  # added in version 'na' (4.0)
        read(">i")  # maximum compressed length
    read(">q")  # uncompressed length
    count = read(">i")
    return list(struct.unpack_from(f">{count}q", info, position))
