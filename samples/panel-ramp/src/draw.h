/* Copyright 2026 Iván Moreno Mendoza
 * SPDX-License-Identifier: MIT-0
 *
 * Boxes and letters on the main screen's picture: 480 x 270 bytes, row by
 * row, 0 dark to 255 full; four times that is a screen of 1920 x 1080. A
 * grey is one of the panel's sixteen levels, 0 to 15, written into the
 * picture as level * 17.
 */
#ifndef DRAW_H
#define DRAW_H

#include <stdint.h>

#define PICTURE_WIDTH 480
#define PICTURE_HEIGHT 270

struct box {
    int x, y, width, height;
};

void draw_clear(uint8_t *picture);
void draw_box(uint8_t *picture, struct box box, int grey);

/* Letters five dots by seven, lower case; g, j, p, q and y reach two dots
 * lower. The letters a to z, the figures, a space, "/" and ">": anything
 * else is drawn as a space, and text_known says whether a text has only
 * these. `scale` pixels a dot. */
int text_known(const char *text);
int text_width(const char *text, int scale);
/* Text whose left edge is at `x` and its first row of dots at `top`. */
void draw_text(uint8_t *picture, const char *text, int x, int top, int scale, int grey);

#endif
