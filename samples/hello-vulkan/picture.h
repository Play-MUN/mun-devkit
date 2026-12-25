/* Copyright 2026 Iván Moreno Mendoza
 * SPDX-License-Identifier: MIT-0
 *
 * What the sample writes on the screen, as rectangles: what it is and how to
 * leave it. Kept apart from the calls that draw it, with no Vulkan here, so
 * that the picture can be made and looked at on any computer
 * (tests/test_vulkan_picture.py).
 */
#ifndef HELLO_VULKAN_PICTURE_H
#define HELLO_VULKAN_PICTURE_H

struct hello_rect {
    int x, y, width, height;
};

/* Room for every rectangle of the picture: a letter is at most ten (two in each of its five rows). */
#define HELLO_RECTS_MOST 800

/* A 3x5 typeface: five rows of three squares a letter, top row first, the
 * left square the high bit. What it has no letter for is left blank. */
static inline unsigned hello_letter(char letter)
{
    static const unsigned short capitals[26] = {
        025755, 065656, 034443, 065556, 074647, 074644, 034553, 055755, 072227, /* A to I */
        011152, 055655, 044447, 057755, 065555, 025552, 065644, 025573, 065655, /* J to R */
        034216, 072222, 055557, 055552, 055775, 055255, 055222, 071247,         /* S to Z */
    };
    switch (letter) {
    case '(': return 012221;
    case ')': return 042224;
    case ',': return 000024;
    case '.': return 000002;
    case '1': return 026227;
    case '3': return 061216;
    default: return letter >= 'A' && letter <= 'Z' ? capitals[letter - 'A'] : 0;
    }
}

/* Writes `text` in squares of `size` pixels, centred in `width`, its top at
 * `y`: a rectangle for each run of squares in a row, from `rects[count]` on.
 * Returns the new count, never past HELLO_RECTS_MOST. */
static inline unsigned hello_write(struct hello_rect *rects, unsigned count, int width, int y, int size, const char *text)
{
    int letters = 0;
    while (text[letters] != '\0')
        letters++;
    int left = (width - (letters * 4 - 1) * size) / 2;
    for (int i = 0; i < letters; i++) {
        unsigned squares = hello_letter(text[i]);
        for (int row = 0; row < 5; row++)
            for (int column = 0, run; column < 3; column += run + 1) {
                for (run = 0; column + run < 3 && (squares >> (14 - row * 3 - column - run) & 1); run++)
                    ;
                if (run > 0 && count < HELLO_RECTS_MOST)
                    rects[count++] = (struct hello_rect){left + (i * 4 + column) * size, y + row * size, run * size, size};
            }
    }
    return count;
}

/* The whole picture for a screen of `width` by `height`, into `rects`, which
 * has room for HELLO_RECTS_MOST. Returns how many there are. The layout is a
 * grid of 96 by 54 units, as large as fits, in the middle of the screen. */
static inline unsigned hello_picture(struct hello_rect *rects, int width, int height)
{
    int unit = width / 96 < height / 54 ? width / 96 : height / 54;
    if (unit < 2)
        unit = 2; /* below this the smaller lines would have no size */
    int top = (height - 54 * unit) / 2;
    unsigned count = hello_write(rects, 0, width, top + 16 * unit, unit, "MUN HELLO (VULKAN)");
    count = hello_write(rects, count, width, top + 25 * unit, unit / 2, "DRAWN WITH VULKAN 1.3, NO ENGINE");
    count = hello_write(rects, count, width, top + 35 * unit, unit * 3 / 5, "PRESS B OR ESC TO LEAVE");
    unsigned kept = 0; /* only what is whole inside the screen: nothing may be drawn past an image's edge */
    for (unsigned i = 0; i < count; i++)
        if (rects[i].x >= 0 && rects[i].y >= 0 && rects[i].x + rects[i].width <= width &&
            rects[i].y + rects[i].height <= height)
            rects[kept++] = rects[i];
    return kept;
}

#endif
