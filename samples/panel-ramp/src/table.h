/* Copyright 2026 Iván Moreno Mendoza
 * SPDX-License-Identifier: MIT-0
 *
 * What the ramp shows on the main screen: the panel's sixteen levels, each
 * a band of its own grey with its number, 0 to 15, and the byte a picture
 * has for it, 0 to 255. Beside the panel, it says which grey is which;
 * without one, it is all there is to see.
 */
#ifndef TABLE_H
#define TABLE_H

#include <stdint.h>

/* The table, in a picture of PICTURE_WIDTH x PICTURE_HEIGHT bytes (draw.h):
 * the bands, `panel`, a line on the front display, and the seconds run. */
void table_draw(uint8_t *picture, const char *panel, unsigned seconds);

/* Where band `level` is in it: its left edge, top, width and height. */
struct box table_band(int level);

#endif
