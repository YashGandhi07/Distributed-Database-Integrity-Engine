"""Controlled, reversible corruption of SSTable data files.

Faults can only be injected below a directory which contains the marker file written by integritycore.cluster, so a
mistyped path cannot damage a real database.
"""

from __future__ import annotations

import os
import random
from dataclasses import asdict, dataclass
from pathlib import Path

MARKER = ".integritycore-cluster"
BLOCK = 4096


class UnsafeTarget(Exception):
    pass


@dataclass(frozen=True)
class Fault:
    kind: str
    file: str
    offset: int
    before: str  # hex
    after: str  # hex; shorter than `before` if the file was truncated

    def undo(self) -> None:
        _write(Path(self.file), self.offset, bytes.fromhex(self.before))

    def as_dict(self) -> dict:
        return asdict(self)


def check_target(path: Path) -> None:
    path = path.resolve()
    if not any((parent / MARKER).exists() for parent in path.parents):
        raise UnsafeTarget(f"{path} does not belong to a cluster created by integritycore")


def _write(path: Path, offset: int, data: bytes) -> None:
    check_target(path)
    with path.open("r+b") as f:
        f.seek(offset)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def replace(path: Path, offset: int, after: bytes, kind: str) -> Fault:
    with path.open("rb") as f:
        f.seek(offset)
        before = f.read(len(after))
    if len(before) != len(after):
        raise ValueError("replacement reaches beyond the end of the file")
    _write(path, offset, after)
    return Fault(kind, str(path), offset, before.hex(), after.hex())


def replace_value(path: Path, value: bytes, corrupt: bytes) -> Fault | None:
    """Replace a cell value and nothing else, so the file stays structurally valid. None if it is not in this file."""
    if len(value) != len(corrupt):
        raise ValueError("a value of another length would also break the structure of the file")
    offset = path.read_bytes().find(value)
    return None if offset < 0 else replace(path, offset, corrupt, "value")


def bit_flip(path: Path, rng: random.Random) -> Fault:
    offset = rng.randrange(path.stat().st_size)
    with path.open("rb") as f:
        f.seek(offset)
        value = f.read(1)[0]
    return replace(path, offset, bytes([value ^ (1 << rng.randrange(8))]), "bit_flip")


def _block(path: Path, rng: random.Random) -> tuple[int, int]:
    size = path.stat().st_size
    offset = rng.randrange((size + BLOCK - 1) // BLOCK) * BLOCK
    return offset, min(BLOCK, size - offset)


def zero_block(path: Path, rng: random.Random) -> Fault:
    """A lost write: a disk block reads as zeros."""
    offset, length = _block(path, rng)
    return replace(path, offset, bytes(length), "zero_block")


def garbage_block(path: Path, rng: random.Random) -> Fault:
    """A misdirected write: a disk block has unrelated content."""
    offset, length = _block(path, rng)
    return replace(path, offset, rng.randbytes(length), "garbage_block")


def truncate(path: Path, rng: random.Random) -> Fault:
    check_target(path)
    size = path.stat().st_size
    offset = rng.randrange(max(0, size - 16 * BLOCK), size)
    with path.open("r+b") as f:
        f.seek(offset)
        before = f.read()
        f.truncate(offset)
    return Fault("truncate", str(path), offset, before.hex(), "")


RANDOM_FAULTS = {"bit_flip": bit_flip, "zero_block": zero_block, "garbage_block": garbage_block, "truncate": truncate}
