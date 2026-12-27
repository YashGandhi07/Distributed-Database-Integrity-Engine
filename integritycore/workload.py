"""Deterministic data: the expected value of every key follows from the seed, so any wrong answer is recognisable."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass


@dataclass(frozen=True)
class Dataset:
    seed: int
    keys: int
    value_size: int = 200

    def value(self, key: int, generation: int = 0) -> str:
        prefix = f"k{key:08d}g{generation:04d}:"
        digest = hashlib.shake_128(f"{self.seed}/{key}/{generation}".encode()).hexdigest(self.value_size)
        return (prefix + digest)[: self.value_size]

    def corrupt(self, key: int, greater: bool, generation: int = 0) -> str:
        """The value with one character changed so that it sorts after, or before, the correct one."""
        value = self.value(key, generation)
        # after the prefix, which stays intact to make the origin of a corrupt value visible
        position = value.index(":") + 1
        while value[position] == ("f" if greater else "0"):
            position += 1
        replacement = "f" if greater else "0"
        return value[:position] + replacement + value[position + 1 :]
