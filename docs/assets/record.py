"""Runs commands in a terminal and keeps what they printed, with the time of every piece: record.py OUT.json COMMAND..."""
import json
import os
import pty
import sys
import time

out, commands, events = sys.argv[1], sys.argv[2:], []
os.environ.update(COLUMNS="118", LINES="40", TERM="xterm-256color")
for command in commands:
    started, chunks = time.monotonic(), []

    def read(fd: int, started: float = started, chunks: list = chunks) -> bytes:
        data = os.read(fd, 65536)
        chunks.append([round(time.monotonic() - started, 2), data.decode(errors="replace")])
        return data

    status = os.waitstatus_to_exitcode(pty.spawn(["/bin/sh", "-c", "stty cols 118 rows 40; " + command], read))
    events.append({"command": command, "chunks": chunks, "status": status, "seconds": round(time.monotonic() - started, 1)})
with open(out, "w") as f:
    json.dump(events, f, indent=1)
