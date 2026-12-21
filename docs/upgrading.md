# Moving a game to a newer devkit

**English** · [Español](upgrading.es.md)

For a game that was started with an earlier revision of the devkit: what
to update, what is built again, what makes another edition of the game,
what becomes of its saves, and how to go back.

`mdk` never edits a project. A newer devkit changes nothing in your
folder except `build/`, which is output; what you want from it in your
own files, you bring in yourself, and this page says how.

The commands are typed in the project's folder, with the project inside
the devkit's as in [your first MUN game](first-game.md); `star-well` is
its name.

## What is yours and what is the devkit's

| Part | Where a project has it | With a newer devkit |
| --- | --- | --- |
| `mdk`, its checks and the simulator | in the devkit | in use at once |
| The C client (`client/c`) and the hardening options (`mk/hardening.mk`) | in the devkit, named by `MUN_DEVKIT` in your makefile | compiled in at your next `mdk build` |
| MUN OS's tools | `.local/mun-os` in the devkit | stay at the earlier revision until `mdk os fetch` |
| The build environment | a container image | another one when its definition changed: `mdk env build` |
| The MUN build of an engine | `.local/` in the devkit | **stays as it was until you build it again** |
| The Godot adapter (`game/addons/mun`) | your own copy | yours to bring up to date |
| `Makefile`, `mun-project.toml`, `README.md`, the sources | your own | yours |

## 1. Before

- Commit your project, so that every later change can be read and undone.
- Keep the package and the record of anything you have given to anyone
  (`build/star-well.mun` or `.img`, and `build/star-well.card.json`):
  `build/` is written again.
- Note the devkit revision you are leaving. It is `commit` in
  `mun-devkit.lock.json` if you have kept that file up to date, and this in
  any case:

```sh
git -C .. log -1 --format=%H
```

## 2. The devkit

```sh
git -C .. fetch origin
git -C .. checkout dev && git -C .. pull --ff-only
../mdk os fetch                  # MUN OS's tools, at the revision this devkit names
../mdk env build                 # the build environment; does nothing new if it has not changed
../mdk doctor                    # every line should say `ok`
```

A project inside the devkit's folder is left where it is: Git does not
know it and does not touch it. Until `mdk os fetch`
the commands go on with the earlier MUN OS; when its tools are not the ones
this devkit names, `mdk doctor` says `differs` and each command warns.

### The engine, for a Godot game

Neither `mdk` nor your makefile knows that the engine in `.local/` was
built by an earlier devkit: the build puts it in the game as it is and
says nothing. The game runs, without what the newer engine brings. With
an engine from before the front display, for instance,
`Mun.front_display()` answers `"unavailable"` where there is a panel too.

See whether anything the engine is made from has changed (`OLD` is the
revision of step 1):

```sh
git -C .. diff --stat OLD HEAD -- client/c mk/hardening.mk tools/env engines/godot3/template engines/godot/template
```

If it lists anything, build your engine again (it takes less than the first
time):

```sh
../engines/godot3/template/build.sh      # Godot 3
../engines/godot/template/build.sh       # Godot 4
```

## 3. Build and try it

```sh
../mdk build
../mdk check
../mdk sim --container
```

Without `--fresh` the simulator hands the game the save the earlier
revision left in `build/sim-card`, which is the thing to see.

- **A C game is compiled again by itself** when the client or the
  hardening options changed: its makefile depends on them.
- **Not when only the build environment changed.** To compile again from
  nothing, remove the build's own files and leave the simulated save:

```sh
rm -rf build/star-well build/content build/compile-commands.json
```

- **`make clean` removes the simulated save too.** It is in
  `build/sim-card`, and `make clean` removes the whole of `build/`. Copy
  that folder elsewhere first if you want to keep it.

## 4. The Godot adapter

`game/addons/mun/mun.gd` is a copy, and you may have changed it. Git can
bring in what changed in the devkit since your copy and keep what you
changed, from three files: yours, the one you started from, and the new
one. For Godot 3 (for Godot 4, write `godot` for `godot3`):

```sh
git -C .. show OLD:engines/godot3/addons/mun/mun.gd > build/mun-old.gd
git merge-file game/addons/mun/mun.gd build/mun-old.gd ../engines/godot3/addons/mun/mun.gd
git diff game/addons/mun
```

`git merge-file` ends with 0 when the two sets of changes do not meet.
Otherwise it ends with the number of places where they do and marks each
in your file with `<<<<<<<`, `=======` and `>>>>>>>`: keep what belongs
and take the marks out. Lines added at the end of the file are such a
place whenever the devkit added some there too.

`OLD` is here the revision your copy came from, which is the one you
started the project with if you have never updated the adapter. An
adapter you have not changed can simply be replaced by the new file.

An earlier adapter goes on working with a newer engine: it lacks what is
new in it, no more. Update the engine and the adapter together when you
want something new from both.

## 5. The rest of what `mdk new` gave you

Make a project of the same name beside yours and compare. It is for
reading: take what you want by hand, and remove it afterwards.

```sh
../mdk new star-well --title "Star Well" --engine godot4 --directory ../star-well-new
diff -r -x build -x .git . ../star-well-new
```

What is worth taking, by when the project was started:

| Started before | In | What | If you leave it |
| --- | --- | --- | --- |
| 19 December 2026 | `Makefile`, C | `make host` and `make test` build into `build-host/` | `make host` puts your computer's program at `build/star-well`; the next `mdk build` takes it as up to date and `mdk check` refuses it (`E-NOT-ELF`). Remove `build/star-well` and build again |
| 19 December 2026 | `mun-project.toml` | no `size_mib` | The package keeps the size named there (64 MiB in those projects). Without the line MUN OS's tool fits it to the game and keeps room for its saves |
| the devkit followed the release v0.1.0-dev.6 | `Makefile`, Godot 4 | the lines with `COMMANDS` | `mdk check` goes on saying `W-HARDEN-BUILD`. With them, it reads the commands the engine was compiled with, and an engine built before they were kept is refused with the reason |

Then write the new revision in `mun-devkit.lock.json`:

```sh
git -C .. log -1 --format=%H     # the value of "commit"
```

That line is a note for you and whoever works on the game: `mdk` does not
compare it with the devkit in use and does not change it. `"engine"`, in
the same file, it does read: leave it as it is.

## 6. The package and its edition

With a devkit that follows v0.1.0-dev.6, `mdk pack` writes
`build/star-well.mun`. An earlier `build/star-well.img` is removed, and
said, once the new package is in place, if it is still the file its
record names.

A console names a game's content by its **edition**. The same content
gives the same edition, whatever it is kept in. What makes another one:

| Change | Another edition |
| --- | --- |
| Packing again, or building again from nothing, with the same devkit | no |
| `README.md`, `mun-devkit.lock.json` | no |
| `size_mib`, given or left out | no (the file's SHA-256 changes) |
| A C game compiled again with a client that changed | **yes**: the program is part of the game |
| A Godot game with an engine built again from changed sources | **yes** |
| Its data, the adapter included | **yes** |
| `card.version`, a colour, a `[menu.ID]`, `[front_display]` | **yes**: the manifest is part of the game |

So moving to a newer devkit usually makes another edition even if you
changed nothing. For a game already in people's hands, move when you have
a new version to publish, and not between two copies of one release.
`edition` in `build/star-well.card.json` says which one a package is.

## 7. Saves

- **In the simulator** the save goes by `card.id`, not by edition: it is
  restored after the move and after going back. Changing `card.id` starts
  another one; the earlier stays under its own name.
- **On a console, a game of the library** has its saves by edition: a
  package of another edition starts without them, and the earlier
  edition's stay with it: putting the earlier package back finds them
  again. MUN OS does not move saves between editions
  ([its library page](https://github.com/Play-MUN/mun-os/blob/v0.1.0-dev.6/docs/library.md#saves)).
- **On a whole card, or an image put in the virtual console,** the save is
  inside the image. **Copying a new package over it destroys the save.**
  Give the new image another name, and keep the one that was played.
- What your game does with a save an earlier version of it wrote is the
  game's: the save names its `schema`, and the game decides which ones it
  reads.

## 8. Going back

```sh
git -C .. checkout OLD
../mdk os fetch
../mdk env build
../engines/godot3/template/build.sh      # a Godot game: the engine is in the same place, built again
git checkout -- .                        # your project, as you committed it in step 1
../mdk build && ../mdk check
../mdk pack
```

`git checkout -- .` discards what you have not committed: look at
`git status` first. The simulator restores the save the newer revision
wrote. The package is the one you had: with the same project, the same
engine and the same e2fsprogs, the image came out byte for byte as before
the move.

A devkit from before 16 December 2026 writes `build/star-well.img` and
knows nothing of `.mun`, so an earlier `build/star-well.mun` stays beside
it. The record, `build/star-well.card.json`, names the file it describes.

## What this page was tried with

Projects started with the devkit of 23 November 2026 (in C), of 16
December (C, Godot 3 and Godot 4) and of 21 December, before it followed
the v0.1.0-dev.6 release (the same three), each with changes of its
developer's in the code, the makefile, the page and the adapter. Each was
played and saved with its own revision, moved to this one, built, checked,
packed (the Godot 4 ones cannot be yet) and played again with its save,
except the Godot 4 project of 16 December, which was only played after the
move; five of them were then taken back. The files of each project outside `build/` were the same bytes
throughout. That was on macOS with Apple Silicon, in the simulator.

The saves of two editions of a game in the library were tried in the
virtual console of MUN OS v0.1.0-dev.6: the new one started without saves,
and the earlier one, put back, found its own. Nothing here was seen on a
console.
