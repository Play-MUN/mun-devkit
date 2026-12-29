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

**A copy of everything.** Git keeps what you commit. It does not keep the
simulator's saves, your packages and their records (all in `build/`, which
Git ignores), nor files of yours it was never told of. A copy of the whole
folder keeps them all; give it a name nothing has yet:

```sh
mkdir ../star-well-before && cp -Rp . ../star-well-before/
```

If `../star-well-before` exists or the copy fails, stop here. Before
continuing, check that the copy includes your project and any saves.

**The project in a Git repository of its own.** This must name your
project's folder. If it names the devkit's, or none, run `git init` in the
project first:

```sh
git rev-parse --show-toplevel
```

**What you have not committed yet.** The move changes some of the same
files, and once mixed Git cannot tell your changes from the move's. Commit
yours where you are, finished or not, and make the move in a branch of its
own. This lists your pending changes and new files:

```sh
git status --short
```

If it lists any:

```sh
git add -A && git commit -m "Before the move"
```

Then the branch:

```sh
git switch -c newer-devkit
```

**The devkit revision you are leaving**, `OLD` from here on. It is
`commit` in `mun-devkit.lock.json` if you have kept that file up to date,
and this in any case:

```sh
git -C .. log -1 --format=%H
```

## 2. The devkit

```sh
git -C .. fetch origin
git -C .. checkout dev && git -C .. pull --ff-only
../mdk os fetch
../mdk env build
../mdk doctor
```

`mdk os fetch` brings MUN OS's tools at the revision this devkit names, and
`mdk env build` does nothing new if the build environment has not changed.
Every line of `mdk doctor` should say `ok`.

A project inside the devkit's folder is left where it is: the devkit's
Git does not know it and does not touch it. If you have changed files of
the devkit itself, Git keeps your changes, and stops with their names
where the newer revision changed the same ones. Until `mdk os fetch` the
commands go on with the earlier MUN OS; when its tools are not the ones
this devkit names, `mdk doctor` says `differs` and each command warns.

### The engine, for a Godot game

The engine in `.local/` is the one the earlier devkit built, until you
build it again. A game made with it runs, without what the newer engine
brings: with one from before the front display, for instance,
`Mun.front_display()` answers `"unavailable"` where there is a panel too.
`mdk build`, `mdk check`, `mdk pack` and `mdk sim` say so
([`W-ENGINE-STALE`](errors.md)), with what changed and the command for
your engine. For Godot 3:

```sh
../engines/godot3/template/build.sh
```

For Godot 4:

```sh
../engines/godot/template/build.sh
```

It takes less than the first time. **Then run `mdk build`**: until then
your game holds the earlier engine, and `mdk` no longer has that engine's
record to know it by, so it says nothing.

An engine of your game's own (`build.sh --out`) is checked by your
makefile's step that takes it, `build.sh --verify`, not by that warning.

## 3. Build and try it

```sh
../mdk build
../mdk check
../mdk sim --container --as-official
```

What changed in the build makes it another edition, and the simulator, as a
console, starts it with no save. `--as-official` hands it the save all the
game's builds share, the folder of `build/sim-card/saves` named with the
game's ID alone, where an `mdk` from before editions kept every save. That
the new build reads it is the thing to see. A Godot 4 game has no edition
with v0.1.0-dev.6 and uses that folder with the option or without it.

- **A C game is compiled again by itself** when the client or the
  hardening options changed: its makefile depends on them.
- If only the build environment changes, you may need a fresh build.
  **`make clean` removes `build/`, including your saves, and in C it
  also removes `build-host/`.** To keep everything, stop the simulator
  and run this block in your project. It prints a new folder's path,
  moves `build/` there and copies any saves into the new `build/`.
  It leaves `build-host/` in place.

```sh
test -d build && test ! -L build &&
test ! -L build/sim-card &&
saved=$(mktemp -d ../star-well-build.XXXXXXXX) &&
printf '%s\n' "$saved" &&
mv build "$saved/build" &&
mkdir build &&
if test -d "$saved/build/sim-card"; then
    cp -Rp "$saved/build/sim-card" build/sim-card
fi
```

If it prints no path, nothing was moved: `build/` is missing, or it or its
`sim-card` is a link. If a later step fails, stop: the original is in
`build/` or in the folder printed above. Check your saves before
continuing.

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

`OLD` is here the revision your copy came from, which is the one you
started the project with if you have never updated the adapter.

`git merge-file` ends with 0 when the two sets of changes do not meet.
Otherwise it ends with the number of places where they do and marks each
in your file with `<<<<<<<`, `=======` and `>>>>>>>`: keep what belongs
and take the marks out. Lines added at the end of the file are such a
place whenever the devkit added some there too.

An adapter you have not changed can simply be replaced by the new file.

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
| the devkit followed the release v0.1.0-dev.6 | `.gitignore`, Godot 4 | `.local/` | An engine of the game's own, built there, is offered to Git as part of the game |
| the devkit followed the release v0.1.0-dev.6 | `Makefile`, Godot 4 | the lines with `COMMANDS` | `mdk check` goes on saying `W-HARDEN-BUILD`. With them, it reads the commands the engine was compiled with, and an engine built before they were kept is refused with the reason |

Then write the new revision in `mun-devkit.lock.json`, as the value of
`commit`:

```sh
git -C .. log -1 --format=%H
```

That line is a note for you and whoever works on the game: `mdk` does not
compare it with the devkit in use and does not change it. `"engine"`, in
the same file, it does read: leave it as it is.

Commit the move by itself, apart from your own work, so that it can be
undone by itself:

```sh
git add -A && git commit -m "Move to a newer devkit"
```

## 6. The package and its edition

With a devkit that follows v0.1.0-dev.6, `mdk pack` writes
`build/star-well.mun`. It takes the place of an earlier package of that
name and of its record; an earlier `build/star-well.img` is removed, and
said, once the new package is in place, if it is still the file its
record names. The ones you had are in the copy of step 1.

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

- **In the simulator** the save goes by edition, as on a console: the new
  build starts without the earlier one's, and going back finds it again.
  With `--as-official`, and always for a Godot 4 game with v0.1.0-dev.6, it
  goes by `card.id` alone, one for every build, and `--fresh` gives up that
  one. Changing `card.id` starts another one; the earlier stays under its own
  name.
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

The devkit first:

```sh
git -C .. checkout OLD
../mdk os fetch
../mdk env build
```

For a Godot game the engine too, which is in the same place and is built
again: the command for yours is in [step 2](#the-engine-for-a-godot-game).

Then your project. **Do not use `git checkout -- .`, `git restore .`,
`git reset --hard` or `git clean` for this**: they throw away what you
have not committed, without asking, and nothing brings it back. Commit
what is pending, in the branch of the move, and choose:

- **You want the project as it was before the move.** Go back to your
  branch (`main` here; `git branch` lists them). The move, and what you did
  after it, stay in `newer-devkit`:

```sh
git switch main
```

- **You want to keep what you did since.** Undo the move alone, by its
  commit, the one the first command shows as "Move to a newer devkit". If a later change of yours touches the same lines, Git stops and
  marks them for you to settle:

```sh
git log --oneline
git revert COMMIT
```

Neither touches files that Git does not know, nor `build/`. If you have
pending changes to a file that differs between the two branches,
`git switch` refuses, names the file and changes nothing.

Then the game:

```sh
../mdk build && ../mdk check
../mdk pack
```

- **The simulated save** of the earlier build is still there under its own
  edition, and going back finds it. An `mdk` from before editions looks
  only at the one all builds share: what you played under an edition stays
  in its folder, for when you come back to the newer one.
- **The save all builds share** is the one of `--as-official`, of every
  game of an `mdk` from before editions, and of a Godot 4 game with
  v0.1.0-dev.6. If you went on with it after the move, it is the newer one
  now. To restore the earlier one, stop the simulator. If both save folders
  exist, this block prepares the copy from step 1 and keeps the
  current save in `current` under the path it prints.

```sh
old=../star-well-before/build/sim-card
test -d "$old" && test ! -L "$old" &&
test -d build && test ! -L build &&
test -d build/sim-card && test ! -L build/sim-card &&
saved=$(mktemp -d ../star-well-saves.XXXXXXXX) &&
printf '%s\n' "$saved" &&
cp -Rp "$old" "$saved/restore" &&
mv build/sim-card "$saved/current" &&
mv "$saved/restore" build/sim-card
```

If it prints no path, nothing was moved: one of the two folders is missing
or is a link. If a later step fails, stop: the current save is in
`build/sim-card` or in `current`, in the folder printed above, and the
earlier one is still in the copy. Check your saves before continuing.

- **The package** comes out as it was: with the same project, the same
  engine and the same e2fsprogs, the image is the same, byte for byte. The
  one you gave to people is in the copy, with its record. A devkit from
  before 16 December 2026 writes `build/star-well.img` and knows nothing
  of `.mun`, so a newer `build/star-well.mun` stays beside it; the record,
  `build/star-well.card.json`, names the file it describes.

Remove `../star-well-before` when you no longer need anything of it.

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

Three of them, one in C, one with Godot 3 and one with Godot 4, were moved
and taken back once more by this page's own commands with work pending: a
source and the adapter edited and not committed, and a file Git had never
been told of. After `git switch` the project's files were the ones from
before the move, byte for byte, the pending ones included; the simulated
save was the copy's; in C and with Godot 3 the same project gave the same
package again, byte for byte. `git revert` kept the work done after the
move. The blocks that clean and that bring a save back were each run twice,
with a move that fails, and without the earlier copy: the latest save was
kept every time.

The saves of two editions of a game in the library were tried in the
virtual console of MUN OS v0.1.0-dev.6: the new one started without saves,
and the earlier one, put back, found its own. Nothing here was seen on a
console.
