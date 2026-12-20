# The front display

**English** · [Español](front-display.es.md)

A MUN console can have a small panel on its front, beside the screen: 256
by 64 pixels, each one of sixteen levels of grey. A game may put pictures
on it while it is played: a score, a countdown, a map, a hint the main
screen does not give.

It is **experimental** in MUN OS, and so it is here: what follows can
change with it. MUN OS's
[page](https://github.com/Play-MUN/mun-os/blob/dev/docs/front-display.md)
is the reference for the panel and for the protocol a game speaks.

This page covers what the devkit does today: a project can say that its
game uses the panel, and `mdk check` and `mdk pack` carry that into the
game package. A simulated panel and a C client come next.

## The panel is an extra

Everything about it is optional, for the game and for the console:

- A console may have no panel. The player may turn it off. It sleeps, and
  it dims a picture that does not change.
- No game sets its brightness or wakes it up. The console decides both.
- A picture a game sends may never be seen, and the game is not told.
- A game must play the same without the panel, when it is busy and when
  it goes away in the middle of a session.

So use it for what adds to the game, never for something the player needs.

## Say that the game uses it

In `mun-project.toml`:

```toml
[front_display]
api = "mun-display/1"
```

That is the whole table. A console gives the panel only to a game whose
package declares it; a game that does not is started without it.

`mdk check` then says so:

```
panel    front display mun-display/1 (experimental): 256 x 64, 16 levels; a console may have none
```

and `mdk pack` writes the declaration into the package, reads the package
back and makes sure a console reads the same API from it. The record
beside the package carries it as `card.front_display`.

Three things to know:

- **The declaration is part of the game's edition.** It is in the
  package's manifest, and the edition names the manifest with the rest of
  the game. The same game with and without the table are two editions.
  Decide before you distribute, not between two copies of one release.
- **A project without the table is packed exactly as before.** Nothing
  about the panel is asked of a game that does not use it.
- **It needs a MUN OS that has the panel** (v0.1.0-dev.6 on). With
  v0.1.0-dev.5 a project that declares the table is refused, and no
  package is made without what the project declares.

## What is refused, and why

All with `E-FRONT-DISPLAY`, before any package is made:

| | Why |
| --- | --- |
| An `api` MUN OS does not know (`"mun-display/2"`, a typing slip) | A console reads that as no declaration: the game would play without the panel and nothing would say why |
| A key other than `api` | MUN OS ignores it, which hides a key written wrong. No key sets brightness or wakes the panel: the console decides those |
| A table with no `api`, or one that is not text | MUN OS's own rule refuses it; its reason is shown |
| The table, with a MUN OS that has no panel | Its consoles give a game none |

## In the simulator

`mdk sim` has no panel to give a game yet. A game that declares one is
told so and runs as it does on a console without a panel: the variable
`MUN_DISPLAY_SOCKET` is absent. That is a session every such game must
pass anyway.

`--env MUN_DISPLAY_SOCKET=...` is refused (`E-SIM-ENV`): the variable is
the session's to set, as on a console.
