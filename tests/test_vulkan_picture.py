# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""What the Vulkan sample writes on the screen (samples/hello-vulkan/
picture.h). The header needs no Vulkan, so this runs on any computer with a
C compiler: a small program prints the picture's rectangles for a screen's
size. That the sample shows this picture is what tests/test_vulkan.py looks
at, in the display server's own screenshot."""

import re
import shutil
import subprocess  # nosec B404: compiles and runs a few lines of C against the sample's header
import tempfile
import unittest
from pathlib import Path

from support import ROOT, needs

CC = shutil.which("cc")
PROGRAM = """#include <stdio.h>
#include <stdlib.h>
#include "picture.h"
int main(int argc, char **argv)
{
    static struct hello_rect rects[HELLO_RECTS_MOST];
    if (argc != 3)
        return 2;
    unsigned count = hello_picture(rects, atoi(argv[1]), atoi(argv[2]));
    printf("%d\\n", HELLO_RECTS_MOST);
    for (unsigned i = 0; i < count; i++)
        printf("%d %d %d %d\\n", rects[i].x, rects[i].y, rects[i].width, rects[i].height);
    return 0;
}
"""
SAYS = ["MUN HELLO (VULKAN)", "DRAWN WITH VULKAN 1.3, NO ENGINE", "PRESS B OR ESC TO LEAVE"]


def build(folder: Path) -> Path:
    """Compile in `folder` the program that prints the picture; returns it."""
    (folder / "print.c").write_text(PROGRAM)
    subprocess.run(  # nosec B603: this computer's compiler by its full path, no shell, on a file written above
        [
            str(CC),
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            f"-I{ROOT / 'samples' / 'hello-vulkan'}",
            "-o",
            str(folder / "print"),
            str(folder / "print.c"),
        ],
        check=True,
        capture_output=True,
    )
    return folder / "print"


def rectangles(program: Path, width: int, height: int):
    """(the room there is for them, [(x, y, width, height)]) on that screen."""
    done = subprocess.run(  # nosec B603: the program compiled above, with two numbers
        [str(program), str(width), str(height)], check=True, capture_output=True, text=True
    )
    room, *lines = done.stdout.splitlines()
    return int(room), [tuple(int(number) for number in line.split()) for line in lines]


def drawn(rects, width: int, height: int):
    """The screen those rectangles leave: a row of bytes a line, 1 where something is written."""
    rows = [bytearray(width) for _ in range(height)]
    for x, y, across, down in rects:
        for row in rows[y : y + down]:
            row[x : x + across] = b"\x01" * across
    return rows


def typeface():
    """{a letter's fifteen squares, as text: the letter}, from the native sample's
    own table (samples/hello-mun/src/draw.c): what reads the picture here is not
    what drew it."""
    source = (ROOT / "samples" / "hello-mun" / "src" / "draw.c").read_text(encoding="utf-8")
    glyphs = re.findall(r"^    G\((\d), (\d), (\d), (\d), (\d)\),", source, re.MULTILINE)
    return {"".join(f"{int(row):03b}" for row in rows): chr(32 + at) for at, rows in enumerate(glyphs)}


def read_writing(rows):
    """The lines of text on a screen given as `drawn` gives it: each band of
    rows with something written is a line five squares high, read square by
    square at its middle. A letter nobody would recognise is a `?`."""
    letters = typeface()
    bands, start = [], None
    for y, row in enumerate([*rows, b""]):
        if any(row) and start is None:
            start = y
        elif not any(row) and start is not None:
            bands.append((start, y))
            start = None
    lines = []
    for top, bottom in bands:
        size = (bottom - top) // 5
        left = min(row.index(1) for row in rows[top:bottom] if 1 in row)
        right = max(row.rindex(1) for row in rows[top:bottom] if 1 in row)
        text = ""
        for x in range(left, right + 1, 4 * size):
            across = [x + size * column + size // 2 for column in range(3)]
            down = [top + size * row + size // 2 for row in range(5)]
            text += letters.get(
                "".join(str(rows[y][at]) if at < len(rows[y]) else "0" for y in down for at in across), "?"
            )
        lines.append(text)
    return lines


@needs("" if CC else "no C compiler on this computer")
class Picture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = Path(tempfile.mkdtemp(prefix="vulkan-picture-"))
        cls.addClassCleanup(shutil.rmtree, scratch, True)
        cls.program = build(scratch)

    def test_it_says_what_it_is_and_how_to_leave_it_on_every_screen(self):
        for width, height in ((1920, 1080), (1280, 720), (3840, 2160), (1024, 768), (640, 480), (720, 1280)):
            with self.subTest(screen=(width, height)):
                room, rects = rectangles(self.program, width, height)
                self.assertLess(len(rects), room)  # none was left out for want of room
                self.assertEqual(read_writing(drawn(rects, width, height)), SAYS)

    def test_the_way_to_leave_can_be_read_from_a_sofa(self):
        # A letter's height on a television, against the common minimum for text seen from ten feet:
        # 24 pixels of a picture 1080 high.
        _, rects = rectangles(self.program, 1920, 1080)
        lowest = max(y for _, y, _, _ in rects)
        square = next(down for _, y, _, down in rects if y == lowest)
        self.assertGreaterEqual(5 * square, 24)

    def test_nothing_is_drawn_past_the_edge_of_a_screen_too_small_for_it(self):
        # Vulkan takes no part to clear outside the image that is drawn into.
        for width, height in ((100, 50), (8, 8), (1, 1), (1920, 20)):
            with self.subTest(screen=(width, height)):
                for x, y, across, down in rectangles(self.program, width, height)[1]:
                    self.assertTrue(0 <= x < x + across <= width and 0 <= y < y + down <= height, (x, y, across, down))


if __name__ == "__main__":
    unittest.main()
