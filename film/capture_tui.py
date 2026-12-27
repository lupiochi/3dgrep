#!/usr/bin/env python3
"""Captures one frame of the real `3dgrep query --tui` viewer for the trailer's console act.

The viewer is interactive, so it is run inside a pseudo-terminal of a fixed size, left to draw
its first frame, and then told to quit. What it wrote is replayed through a small terminal
emulator (cursor moves, erases and 24-bit colours: the handful of sequences the viewer uses)
into a grid of cells, and the grid is saved as JSON: every cell's character and colour. Nothing
is redrawn or invented here; the film typesets exactly these cells (Braille cells dot by dot).

Run from the 3dgrep folder:  python3 -I film/capture_tui.py
Needs the built ./3dgrep and writes film/target/triad.3dg (an index of testdata/) and
film/data/tui_frame.json. Standard library only.
"""
import fcntl
import json
import os
import pty
import select
import struct
import subprocess
import sys
import termios
import time

COLS, ROWS = 118, 34
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = os.path.join(ROOT, "film", "target", "triad.3dg")
OUT = os.path.join(ROOT, "film", "data", "tui_frame.json")
QUERY = ["./3dgrep", "query", "--structure", "testdata/serine_proteases/1SGT.cif",
         "-r", "A:57,A:102,A:195", "--tui", INDEX]


def capture():
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(ROOT)
        os.environ["TERM"] = "xterm-256color"
        os.environ["COLORTERM"] = "truecolor"
        os.execv(QUERY[0], QUERY)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLS, 0, 0))
    data = b""

    def pump(seconds):
        nonlocal data
        end = time.time() + seconds
        while time.time() < end:
            ready, _, _ = select.select([fd], [], [], 0.05)
            if ready:
                try:
                    chunk = os.read(fd, 65536)
                except OSError:
                    return
                if not chunk:
                    return
                data += chunk

    pump(1.5)
    os.write(fd, b"j")  # move the selection from the query's own structure to the 1CSE hit
    pump(0.6)
    shown = len(data)
    os.write(fd, b"q")
    pump(0.5)
    try:
        os.kill(pid, 15)
    except ProcessLookupError:
        pass
    try:
        os.waitpid(pid, 0)
    except ChildProcessError:
        pass
    return data[:shown].decode("utf-8", "replace")


def replay(text):
    """The screen after `text`: ROWS x COLS cells of [char, [r, g, b], bold, dim, inverse]."""
    blank = lambda: [" ", [222, 226, 231], False, False, False]
    grid = [[blank() for _ in range(COLS)] for _ in range(ROWS)]
    row = col = 0
    fg, bold, dim, inverse = [222, 226, 231], False, False, False
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == "\x1b":
            kind = text[i + 1] if i + 1 < n else ""
            if kind == "[":
                j = i + 2
                while j < n and not ("@" <= text[j] <= "~"):
                    j += 1
                body, final = text[i + 2:j], text[j] if j < n else ""
                i = j + 1
                if body[:1] in "?>":
                    continue
                nums = [int(p) if p.isdigit() else 0 for p in body.split(";")] if body else []
                first = nums[0] if nums else 0
                if final == "H":
                    row = max(1, first) - 1
                    col = (max(1, nums[1]) - 1) if len(nums) > 1 else 0
                elif final == "C":
                    col += max(1, first)
                elif final == "X":
                    for c in range(col, min(COLS, col + max(1, first))):
                        grid[row][c] = blank()
                elif final == "K":
                    for c in range(col, COLS):
                        grid[row][c] = blank()
                elif final == "J":
                    grid = [[blank() for _ in range(COLS)] for _ in range(ROWS)]
                elif final == "m":
                    if not nums:
                        nums = [0]
                    k = 0
                    while k < len(nums):
                        code = nums[k]
                        if code == 0:
                            fg, bold, dim, inverse = [222, 226, 231], False, False, False
                        elif code == 1:
                            bold = True
                        elif code == 2:
                            dim = True
                        elif code == 22:
                            bold = dim = False
                        elif code == 7:
                            inverse = True
                        elif code == 27:
                            inverse = False
                        elif code in (38, 48) and k + 4 < len(nums) and nums[k + 1] == 2:
                            if code == 38:
                                fg = nums[k + 2:k + 5]
                            k += 4
                        k += 1
                continue
            if kind in "]P":  # OSC and DCS strings end at ESC \ or BEL
                j = i + 2
                while j < n and text[j] != "\x07" and text[j:j + 2] != "\x1b\\":
                    j += 1
                i = j + (1 if j < n and text[j] == "\x07" else 2)
                continue
            i += 2
            continue
        if ch == "\n":
            row = min(ROWS - 1, row + 1)
        elif ch == "\r":
            col = 0
        elif ch >= " ":
            if row < ROWS and col < COLS:
                grid[row][col] = [ch, list(fg), bold, dim, inverse]
            col += 1
        i += 1
    return grid


def main():
    os.makedirs(os.path.dirname(INDEX), exist_ok=True)
    subprocess.run(["./3dgrep", "index", "-o", INDEX, "testdata/serine_proteases"], cwd=ROOT,
                   check=True, stdout=subprocess.DEVNULL)
    grid = replay(capture())
    lines = ["".join(cell[0] for cell in line).rstrip() for line in grid]
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"command": " ".join(QUERY[:-1] + ["triad.3dg"]), "cols": COLS, "rows": ROWS,
                   "lines": lines, "cells": grid}, f, ensure_ascii=False)
    print("\n".join(lines))
    print(f"wrote {OUT}", file=sys.stderr)


if __name__ == "__main__":
    main()
