# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""Reading a picture in a test: a PNG of 8-bit RGB or RGBA, as the session's
display server writes its screenshots, with the standard library only."""

import struct
import zlib
from pathlib import Path
from typing import List, Tuple

Pixel = Tuple[int, int, int]


def read_png(path: Path) -> Tuple[int, int, List[bytes]]:
    """(width, height, rows): each row is its pixels' bytes, three a pixel."""
    data = Path(path).read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path} is not a PNG")
    width, height, depth, kind = struct.unpack(">IIBB", data[16:26])
    if depth != 8 or kind not in (2, 6):
        raise ValueError(f"{path}: only 8-bit RGB and RGBA are read here")
    size = 3 if kind == 2 else 4
    packed, at = b"", 8
    while at < len(data):
        length, name = struct.unpack(">I4s", data[at : at + 8])
        if name == b"IDAT":
            packed += data[at + 8 : at + 8 + length]
        at += 12 + length
    raw = zlib.decompress(packed)
    stride = width * size
    rows: List[bytes] = []
    before = bytearray(stride)
    for y in range(height):
        start = y * (stride + 1)
        method, line = raw[start], bytearray(raw[start + 1 : start + 1 + stride])
        for x in range(stride):
            left = line[x - size] if x >= size else 0
            up, corner = before[x], (before[x - size] if x >= size else 0)
            if method == 1:
                line[x] = (line[x] + left) & 255
            elif method == 2:
                line[x] = (line[x] + up) & 255
            elif method == 3:
                line[x] = (line[x] + (left + up) // 2) & 255
            elif method == 4:
                guess = left + up - corner
                near = min((abs(guess - left), 0, left), (abs(guess - up), 1, up), (abs(guess - corner), 2, corner))
                line[x] = (line[x] + near[2]) & 255
        before = line
        rows.append(bytes(line) if size == 3 else bytes(b for i, b in enumerate(line) if i % 4 != 3))
    return width, height, rows


def pixel(rows: List[bytes], x: int, y: int) -> Pixel:
    return tuple(rows[y][x * 3 : x * 3 + 3])  # type: ignore[return-value]
