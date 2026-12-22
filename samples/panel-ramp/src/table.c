/* Copyright 2026 Iván Moreno Mendoza
 * SPDX-License-Identifier: MIT-0
 */
#include "table.h"

#include <stdio.h>

#include "draw.h"

enum {
    LEVELS = 16,
    LEFT = 60, /* the first band; the names of the two rows of figures are to its left */
    TOP = 56,
    BAND_WIDTH = 25,
    BAND_HEIGHT = 104,
    LEVEL_TOP = 168, /* the rows of figures under the bands */
    VALUE_TOP = 182,
    TEXT = 15, /* greys of the letters */
    QUIET = 9
};

static void centred(uint8_t *picture, const char *text, int middle, int top, int scale, int grey)
{
    draw_text(picture, text, middle - text_width(text, scale) / 2, top, scale, grey);
}

struct box table_band(int level)
{
    return (struct box){LEFT + level * BAND_WIDTH, TOP, BAND_WIDTH, BAND_HEIGHT};
}

void table_draw(uint8_t *picture, const char *panel, unsigned seconds)
{
    char text[32];
    draw_clear(picture);
    centred(picture, "mun panel ramp", PICTURE_WIDTH / 2, 20, 2, TEXT);
    /* A thin frame: without it the darkest bands have no edge to be seen by. */
    draw_box(picture, (struct box){LEFT - 1, TOP - 1, LEVELS * BAND_WIDTH + 2, BAND_HEIGHT + 2}, QUIET);
    draw_text(picture, "level", LEFT - 36, LEVEL_TOP, 1, QUIET);
    draw_text(picture, "value", LEFT - 36, VALUE_TOP, 1, QUIET);
    for (int level = 0; level < LEVELS; level++) {
        struct box band = table_band(level);
        draw_box(picture, band, level);
        snprintf(text, sizeof text, "%d", level);
        centred(picture, text, band.x + BAND_WIDTH / 2, LEVEL_TOP, 1, TEXT);
        snprintf(text, sizeof text, "%d", level * 17);
        centred(picture, text, band.x + BAND_WIDTH / 2, VALUE_TOP, 1, TEXT);
    }
    centred(picture, panel, PICTURE_WIDTH / 2, 206, 1, TEXT);
    snprintf(text, sizeof text, "%u", seconds);
    centred(picture, text, PICTURE_WIDTH / 2, 222, 2, TEXT);
    centred(picture, "b or escape to leave", PICTURE_WIDTH / 2, 250, 1, QUIET);
}
