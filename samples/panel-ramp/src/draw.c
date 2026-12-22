/* Copyright 2026 Iván Moreno Mendoza
 * SPDX-License-Identifier: MIT-0
 */
#include "draw.h"

#include <string.h>

static void paint(uint8_t *picture, int x, int y, int grey)
{
    if (x < 0 || x >= PICTURE_WIDTH || y < 0 || y >= PICTURE_HEIGHT)
        return;
    grey = grey < 0 ? 0 : grey > 15 ? 15 : grey;
    picture[y * PICTURE_WIDTH + x] = (uint8_t)(grey * 17);
}

void draw_clear(uint8_t *picture)
{
    memset(picture, 0, PICTURE_WIDTH * PICTURE_HEIGHT);
}

void draw_box(uint8_t *picture, struct box box, int grey)
{
    for (int y = box.y; y < box.y + box.height; y++)
        for (int x = box.x; x < box.x + box.width; x++)
            paint(picture, x, y, grey);
}

/* ---- letters ---- */

struct glyph {
    char letter;
    const char *rows[9]; /* seven, or nine for a letter that reaches lower; '#' is a dot */
};

static const struct glyph GLYPHS[] = {
    {' ', {"...", "...", "...", "...", "...", "...", "..."}},
    {'/', {"....#", "....#", "...#.", "..#..", ".#...", "#....", "#...."}},
    {'>', {"#...", ".#..", "..#.", "...#", "..#.", ".#..", "#..."}},
    {'a', {".....", ".....", ".###.", "....#", ".####", "#...#", ".####"}},
    {'b', {"#....", "#....", "####.", "#...#", "#...#", "#...#", "####."}},
    {'c', {".....", ".....", ".####", "#....", "#....", "#....", ".####"}},
    {'d', {"....#", "....#", ".####", "#...#", "#...#", "#...#", ".####"}},
    {'e', {".....", ".....", ".###.", "#...#", "#####", "#....", ".###."}},
    {'f', {"..##.", ".#...", "####.", ".#...", ".#...", ".#...", ".#..."}},
    {'g', {".....", ".....", ".####", "#...#", "#...#", "#...#", ".####", "....#", ".###."}},
    {'h', {"#....", "#....", "####.", "#...#", "#...#", "#...#", "#...#"}},
    {'i', {".#.", "...", "##.", ".#.", ".#.", ".#.", "###"}},
    {'j', {"..#", "...", ".##", "..#", "..#", "..#", "..#", "..#", "##."}},
    {'k', {"#....", "#....", "#..#.", "#.#..", "##...", "#.#..", "#..#."}},
    {'l', {"##.", ".#.", ".#.", ".#.", ".#.", ".#.", "###"}},
    {'m', {".....", ".....", "##.#.", "#.#.#", "#.#.#", "#.#.#", "#.#.#"}},
    {'n', {".....", ".....", "#.##.", "##..#", "#...#", "#...#", "#...#"}},
    {'o', {".....", ".....", ".###.", "#...#", "#...#", "#...#", ".###."}},
    {'p', {".....", ".....", "####.", "#...#", "#...#", "#...#", "####.", "#....", "#...."}},
    {'q', {".....", ".....", ".####", "#...#", "#...#", "#...#", ".####", "....#", "....#"}},
    {'r', {".....", ".....", "#.##.", "##..#", "#....", "#....", "#...."}},
    {'s', {".....", ".....", ".####", "#....", ".###.", "....#", "####."}},
    {'t', {".#...", ".#...", "####.", ".#...", ".#...", ".#..#", "..##."}},
    {'u', {".....", ".....", "#...#", "#...#", "#...#", "#..##", ".##.#"}},
    {'v', {".....", ".....", "#...#", "#...#", "#...#", ".#.#.", "..#.."}},
    {'w', {".....", ".....", "#...#", "#...#", "#.#.#", "#.#.#", ".#.#."}},
    {'x', {".....", ".....", "#...#", ".#.#.", "..#..", ".#.#.", "#...#"}},
    {'y', {".....", ".....", "#...#", "#...#", "#...#", "#...#", ".####", "....#", ".###."}},
    {'z', {".....", ".....", "#####", "...#.", "..#..", ".#...", "#####"}},
    {'0', {".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."}},
    {'1', {"..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."}},
    {'2', {".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"}},
    {'3', {".###.", "#...#", "....#", "..##.", "....#", "#...#", ".###."}},
    {'4', {"...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."}},
    {'5', {"#####", "#....", "####.", "....#", "....#", "#...#", ".###."}},
    {'6', {".###.", "#....", "#....", "####.", "#...#", "#...#", ".###."}},
    {'7', {"#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."}},
    {'8', {".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."}},
    {'9', {".###.", "#...#", "#...#", ".####", "....#", "....#", ".###."}},
};

/* The glyph of a letter, or NULL when there is none. */
static const struct glyph *glyph_of(char letter)
{
    for (size_t n = 0; n < sizeof GLYPHS / sizeof GLYPHS[0]; n++)
        if (GLYPHS[n].letter == letter)
            return &GLYPHS[n];
    return NULL;
}

int text_known(const char *text)
{
    for (; *text; text++)
        if (!glyph_of(*text))
            return 0;
    return 1;
}

static int glyph_width(const struct glyph *glyph)
{
    return (int)strlen((glyph ? glyph : &GLYPHS[0])->rows[0]); /* an unknown letter is a space */
}

int text_width(const char *text, int scale)
{
    int width = 0;
    for (const char *letter = text; *letter; letter++)
        width += (glyph_width(glyph_of(*letter)) + 1) * scale;
    return width > 0 ? width - scale : 0; /* no gap after the last */
}

void draw_text(uint8_t *picture, const char *text, int x, int top, int scale, int grey)
{
    int left = x;
    for (; *text; text++) {
        const struct glyph *glyph = glyph_of(*text);
        int width = glyph_width(glyph);
        for (int row = 0; glyph && row < 9 && glyph->rows[row]; row++)
            for (int column = 0; column < width; column++)
                if (glyph->rows[row][column] == '#')
                    draw_box(picture, (struct box){left + column * scale, top + row * scale, scale, scale}, grey);
        left += (width + 1) * scale;
    }
}
