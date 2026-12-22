/* Copyright 2026 Iván Moreno Mendoza
 * SPDX-License-Identifier: MIT-0
 *
 * The main screen's table on any computer (`make test`): each of the
 * panel's levels is there with its own grey, and the letters it and main.c use exist.
 * With a file name, the picture is also written to it, as a PGM, to look at.
 */
#include <stdio.h>
#include <string.h>

#include "draw.h"
#include "table.h"

static int failed;

static void check(int good, const char *what, int level)
{
    if (!good) {
        fprintf(stderr, "test_table: level %d: %s\n", level, what);
        failed = 1;
    }
}

int main(int argc, char **argv)
{
    static uint8_t picture[PICTURE_WIDTH * PICTURE_HEIGHT], later[sizeof picture];
    table_draw(picture, "no front display here", 7);
    for (int level = 0; level < 16; level++) {
        struct box band = table_band(level);
        int same = 1;
        /* The byte of level n is n * 17, so that 15 is 255 (mun_display.h). */
        for (int y = band.y; y < band.y + band.height; y++)
            for (int x = band.x; x < band.x + band.width; x++)
                same &= picture[y * PICTURE_WIDTH + x] == level * 17;
        check(same, "its band is not all of its grey", level);
        check(band.x >= 0 && band.x + band.width <= PICTURE_WIDTH, "its band is off the picture", level);
    }
    table_draw(later, "no front display here", 4000000000u);
    check(memcmp(picture, later, sizeof picture) != 0, "the count of seconds is not in the picture", 0);
    check(text_known("the front display is sent these sixteen greys") && text_known("the front display is busy") &&
              text_known("no front display here") && text_known("mun panel ramp level value b or escape to leave 0123456789"),
          "a letter has no glyph", 0);
    if (argc > 1) {
        FILE *file = fopen(argv[1], "wb");
        if (!file)
            return 2;
        fprintf(file, "P5\n%d %d\n255\n", PICTURE_WIDTH, PICTURE_HEIGHT);
        fwrite(picture, 1, sizeof picture, file);
        fclose(file);
    }
    puts(failed ? "test_table: failed" : "test_table: ok");
    return failed;
}
