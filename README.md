# MUN Devkit

**English** · [Español](README.es.md)

[![Checks](https://github.com/Play-MUN/mun-devkit/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/Play-MUN/mun-devkit/actions/workflows/checks.yml)
[![Licence: Apache-2.0 and MIT-0](https://img.shields.io/badge/licence-Apache--2.0%20%C2%B7%20MIT--0-blue)](docs/licensing.md)

Tools for making and porting games for MUN™: a host tool (`mdk`), a small
static C client for what a console gives a game, a session simulator, and a
sample that goes from source to the image a console runs.

A MUN game is an ordinary AArch64 Linux program that follows a few contracts
of [MUN OS](https://github.com/Play-MUN/mun-os): a manifest that describes
it, a runtime profile, facts in the environment, and saves the console keeps
for it. The devkit does not replace or wrap those contracts. It reuses MUN
OS's own tool and validator for the game's image, so an image `mdk` makes is
one the console's code has already read.

These pages call a game by its title, and the file it reaches a console in
by what it is: the game package `build/NAME.mun` that `mdk pack` writes
with a MUN OS that reads them, as v0.1.0-dev.6, the release this devkit is
checked against, does; with v0.1.0-dev.5, the disk image `build/NAME.img`.
The format keeps its technical
names as MUN OS spells them: a manifest's `[card]` table, `MUN_CARD_ID`, the
`mun-card` tool and the record `NAME.card.json`.

## The project

MUN is an independent video game console in development, built around
playing offline and owning your games. Play MUN makes it:
[playmun.com](https://playmun.com). The devkit is one of its two open
repositories:

| | |
| --- | --- |
| [MUN OS](https://github.com/Play-MUN/mun-os) | The console's open operating system. It runs on your computer in QEMU, and a game packed with the devkit runs in it |
| [Running a game](https://github.com/Play-MUN/mun-os/blob/v0.1.0-dev.6/docs/runtime.md) | The session a game gets: its runtime profile, its environment, how it ends |
| [Saves](https://github.com/Play-MUN/mun-os/blob/v0.1.0-dev.6/docs/saves.md) | What a save is, the service that writes it and every code it answers with |
| [The game's image](https://github.com/Play-MUN/mun-os/blob/v0.1.0-dev.6/docs/game-cards.md) | Its format, its manifest and the tool that makes it (`mun-card`) |
| [The library](https://github.com/Play-MUN/mun-os/blob/v0.1.0-dev.6/docs/library.md) | Experimental in v0.1.0-dev.6: game packages taken from the console or from a microSD, their edition and where their saves are kept |
| [Bring a game to MUN](https://github.com/Play-MUN/mun-os/blob/v0.1.0-dev.6/docs/guides/port-a-game.md) | MUN OS's own guide to porting a game, step by step |

Those pages are the contracts as v0.1.0-dev.6 states them, the release of
MUN OS this repository is checked against (`mun-os.lock.json`). MUN OS's
`dev` branch prepares the next one.

## Status

**MUN Devkit — Compatible with MUN OS v0.1.0-dev.6.** The devkit has no
numbered release yet, so its [changelog](CHANGELOG.md) says *Unreleased*.
It will have version numbers of its own when it is released; MUN OS's are
not the devkit's.

Early. Everything listed here has been seen on computers: the checks, the
build environment and the session simulator. One game made with an earlier
revision of the devkit, with Godot 3, has also been played on a console
([what that shows](docs/compatibility.md#what-a-console-has-shown)). The
last column says what each part still needs a console for.
**Available** follows the contracts of the MUN OS revision this devkit is
checked against (`mun-os.lock.json`) and is part of every pull request's
checks. **Beta** is a profile no released MUN OS has yet: what it promises
may change until one does, and no package of a game is made for it.

| Part | State | Not yet seen on a console |
| --- | --- | --- |
| `mdk doctor`, `os`, `env`, `new`, `build`, `check`, `pack`, `sim` | **Available** on macOS (Apple Silicon) and on Linux ARM64 with a container runtime: every pull request runs the whole journey there (Ubuntu 24.04). On Linux x86-64 the host checks run; building for a console there needs emulation and has not been tried | A package made with the pinned MUN OS. One made with an earlier revision was started, played and closed on a console |
| MUN OS followed | **Available**: v0.1.0-dev.6, a development preview released by MUN OS (`mun-os.lock.json`). An unreleased revision can be checked against as strictly, on one computer ([below](#another-revision-of-mun-os)) | — |
| Static C client (`client/c`): session facts, restore and acknowledged save | **Available**: tested against the simulator and against save files as a console writes them | Saves written on a console by a game in C. They have been in MUN OS's virtual console |
| Session simulator | **Available**: the session's layout, the save service and its codes, how a session ends (with every process of the game, on Linux), the launch steps it takes itself and the notes a console would give of the saves, some of them named as MUN OS v0.1.0-dev.6 names them ([more](#the-simulator)) | What it does not reproduce: the sandbox, the devices, a console's storage, a picture on a screen |
| Directory saves (`[saves]`) | **Available**: checked by MUN OS's rule, written into the game's manifest, and simulated with one capture at the end of a session ([more](#directory-saves-in-the-simulator)) | The captures a console takes during play; a power cut or storage taken out |
| A MUN Shape package (`card.shape`) | **Available**: judged by the checker a console reads it with; the copy that was checked is the one on the card ([more](#the-card)) | How a console draws it |
| A game's own menu (`[menu.ID]`, `MUN_MENU_ENTRY`), from MUN OS v0.1.0-dev.6 | **Available**: judged by MUN OS's rule, written by its card tool into the game's manifest in the order declared, read back from the image, and simulated with the variable set for an option and absent for Play ([more](#the-card)). With v0.1.0-dev.5, which has no menu, a project that declares one is refused (`E-MENU`) | The row of options on a console, and an option chosen there. Both have been seen in MUN OS's virtual console |
| The front display (`[front_display]`, `MUN_DISPLAY_SOCKET`), from MUN OS v0.1.0-dev.6 | **Experimental**, as it is in MUN OS: a project declares it, `mdk check` judges the declaration by MUN OS's rule and `mdk pack` carries it into the package ([more](docs/front-display.md)). `mdk sim` gives the game a simulated panel, writes its pictures and runs it with the panel absent, busy, lost or asleep (on Linux; `--container` on macOS). A C client, `client/c/mun_display.h`, `Mun.front_display()` in the Godot 4 and Godot 3 adapters, and four samples, `samples/panel-ramp`, `samples/panel-sonar`, `samples/panel-lock` and `samples/panel-terminal` | A panel |
| Sample `samples/hello-mun` (C; SDL2, OpenGL, OpenAL; profile `linux-arm64-gl-v0`) | **Available**: builds, passes the checks, packs, and runs in the simulator, drawing with Mesa's software renderer | A display, sound, a controller |
| Godot 3 (`engines/godot3`): a GDScript adapter, the MUN build of the engine and a sample | **Available**, with one engine build, named in `engines/godot3/engine.pin`: FRT, built from its pinned sources by `engines/godot3/template/build.sh` with a UNIX-socket stream, the game's pack taken from the card's content and the devkit's hardening. The sample builds, passes `mdk check`, packs, saves and restores, draws in software and ends cleanly on SIGTERM, all in the simulator ([more](engines/godot3/README.md)) | This build of the engine. An earlier build of the same version drew, saved and restored on a console ([more](engines/godot3/README.md#on-a-console)) |
| Godot 4.7.2 (`engines/godot`): a GDScript adapter, the MUN build of the engine and a sample | **Beta**: exactly one build, 4.7.2-stable, fetched and verified by `engines/godot/fetch.sh` and built by `engines/godot/template/build.sh` with the game's pack taken from the card's content, SIGTERM as the engine's own quit, every end bounded (2.5 s, then status 70) and the devkit's hardening. The sample builds, saves, restores and ends cleanly in the simulator. A Godot 4 game needs a display server, which only the beta profile below gives: no package of the game is made for it ([more](engines/godot/README.md)) | Everything: no package yet |
| A display server and Vulkan 1.3 (profile `linux-arm64-wayland-v0`, off unless a project names it) | **Beta**: no released MUN OS has this profile yet, in which a game draws through a display server and may use Vulkan 1.3. A project that names it can be built and checked against the devkit's record of it, and `mdk sim --container` gives its session a display server of its own (Weston, with no screen), a cache and a software Vulkan device: `samples/hello-vulkan` and the Godot 4 sample draw there, and the display server's own screenshot shows it. `mdk pack` refuses it (`E-PROFILE-BETA`). OpenGL and the profiles a released MUN OS has are unchanged | A console's GPU, its driver and its speed: nothing about them is known from this |
| Other engines | Nothing yet | |

What changed, and when, is in the [changelog](CHANGELOG.md). Which MUN OS
the devkit works with, and what each of its steps establishes, is in
[compatibility with MUN OS](docs/compatibility.md).

The runtime profiles are MUN OS's and are provisional there: its documents
say they are measured in virtual machines only.

## What you need

- Python 3.9 or later.
- MUN OS's own tools, at the revision `mun-os.lock.json` names. `mdk os
  fetch` clones exactly that revision into `.local/mun-os`; `--mun-os` or
  `MUN_OS_DIR` name another checkout, and `../mun-os` beside the devkit is
  used when there is no other. `mdk` reports the revision it finds and says
  when it differs from the pinned one.
- e2fsprogs 1.47 or later, to make the game's image (macOS: `brew install e2fsprogs`).
- Git, which `mdk os fetch` clones MUN OS with.
- A container runtime that runs `linux/arm64` (`docker`), to build for a
  console. On an ARM64 computer the build runs natively.
- Only for the devkit's own tests (`make check`): `make` and a C compiler
  on your computer, for which the C client's tests and the C sample's are
  built (the sample's with `gcc`, or the compiler `CC` names).

`./mdk doctor` checks Python, MUN OS's tools, e2fsprogs and the container
runtime, and says what to do about a missing one.

## From nothing to a saved game

New to MUN? [Your first MUN game](docs/first-game.md) is one page from an
empty folder to a game that saves and restores, in C, with Godot 3 or with
Godot 4. A game you already have comes to a newer devkit as
[moving a game to a newer devkit](docs/upgrading.md) says.

The notes after `#` are not part of a command. The terminal of macOS (zsh)
takes them as if they were when you paste a line: type
`setopt interactive_comments` in it first.

In short, for a new game in C:

```sh
./mdk doctor                    # what this computer has and lacks
./mdk os fetch                  # once: MUN OS's tools at the pinned revision
./mdk env build                 # once: the build environment (needs the network)

./mdk new star-well --title "Star Well" --id org.example.star-well
cd star-well
../mdk build                    # compile inside the environment
../mdk check                    # the build against its runtime profile
../mdk pack                     # build/star-well.mun (or .img), and a record of what is in it
../mdk sim --container --fresh --env MUN_HELLO_HEADLESS=1 \
           --env "MUN_HELLO_SCRIPT=up up up save wait quit"     # a session that saves
../mdk sim --container --env MUN_HELLO_HEADLESS=1 \
           --env "MUN_HELLO_SCRIPT=up save wait quit"           # the next one restores
```

`mdk pack` makes what the MUN OS in use reads. With one whose card tool
writes game packages, that is `build/NAME.mun`, the file a console takes
from its library (MUN OS's `docs/library.md`); its name must follow the
console's rule, which `mdk check` and `mdk pack` ask of that tool before
anything is written (`E-PACKAGE-NAME`). With v0.1.0-dev.5 it is the disk image `build/NAME.img`.
A tool that goes on from a pack (a release script) runs `mdk pack --json`
and reads the one JSON object on standard output, never the sentences:
`made`, with the package's name, size and SHA-256 and its record's, or
`failed`, with the error. It takes a package only from status 0 and a whole
`made`. The answer comes after the package is in place: if it cannot be
written (`E-PACK-RESULT`), the package stays and the tool runs the pack
again.
The record, `build/NAME.card.json`, names the file it describes, its
SHA-256 and, when the MUN OS in use gives it, the game's edition
([below](#the-card)). A project packed with one revision and then with the
other keeps one image: once the new one is in place, the earlier file of
the other kind is removed if it is still, as it is removed, the file the
last record names, with its bytes. One changed, replaced or made a link
meanwhile stays under its name; if that name has been taken again, it is
kept in `build/.mdk-previous-*/` and `W-CARD-CLEANUP` says where. A file
still open for writing elsewhere (an image attached to a virtual console,
for instance) can change unseen: detach it before packing again.

`mdk new` copies the native sample under the project's name (`--engine
godot3` or `--engine godot4` copies that engine's sample instead); from then
on the project is its own. `tests/test_journey.py` runs exactly these steps and
requires each result. `make sample` at the top builds and packs the sample
itself; `make check` runs the tests this computer can run and names the ones
it skipped, and `make check-full` fails on any it cannot run.

`make dev-tools` installs the four Python analysers (bandit, mypy, pyflakes
and ruff) at pinned versions and hashes (`tools/dev-requirements.txt`) into
`.local/venv`, and `make analyse` runs them. A warning is fixed, or, when
it is not a defect, marked on its own line with the rule and the reason
(`# nosec B603: ...`); never for a file or a rule as a whole. mypy checks
`mdk` for Python 3.9 (`mypy.ini`) and must find nothing. The C
sources are compiled with the compiler's analyser in the build environment
and give no warning.

To try the game in MUN OS's virtual console, start one as MUN OS's
`docs/getting-started.md` says, from its checkout (`.local/mun-os` after
`mdk os fetch`), copy the image to its `.local/gamecards/NAME.img` (a
`NAME.mun` is the same image) and put it in with `./mun dev vm play
card-attach NAME`, or start with `./mun play --card NAME`. Played that way
it is a whole card, and its save is kept on that card, with either
revision: **the saves are inside `.local/gamecards/NAME.img`**, so copying
a new package over that file deletes them. Keep a copy first, or give the
new one another name. After the virtual console restarts, put the card in
again with `card-attach`. On a console whose library is enabled (experimental in
v0.1.0-dev.6; MUN OS's `docs/library.md`), copy `NAME.mun` into a folder
named `MUN` at the root of an exFAT microSD and open **Games**: the save is
kept on the console, by the package's edition, so a package whose game
changed is a new edition and starts without saves.

### Another revision of MUN OS

`mun-os.lock.json` is the revision of MUN OS this devkit was checked
against. `mdk` tells two things apart about the MUN OS it finds: whether
the tools it reads from it are the pinned ones, and whether it is the very
commit. Other tools are a warning; the same tools at another commit are
said without one. With `MDK_STRICT_PIN=1` only the very commit passes. To work against a MUN OS that is not
released yet, record that exact revision on your own computer and ask for
it by name:

```sh
mdk os reference --mun-os ../mun-os      # its commit, tool tree and file hashes, kept in .local/
MDK_OS_REFERENCE=development MDK_STRICT_PIN=1 mdk check --mun-os ../mun-os   # that checkout, held to that very revision
```

Recording a revision does not choose it. `MDK_OS_REFERENCE` says what the
MUN OS in use is compared with; `--mun-os`, or `MUN_OS_DIR` for every
command of a terminal, says which one is in use. Without either, `mdk`
takes the copy `mdk os fetch` made, when there is one, before a `mun-os`
beside the devkit, and goes on reading the released tools. Give `build`,
`pack` and `sim` the same; the line that begins with `MUN OS tools:` names
the checkout each one read.

Strict mode then refuses another commit, and also a change made there since
the commit to anything `mdk` reads (`E-OS-PIN`); a checkout with such a
change is not recorded either (`E-OS-REFERENCE`). Nothing about it is
written into the devkit, and without the variable the published pin is
used, as always.

### The build environment

`mdk build` runs the project's build command in a Debian 13 ARM64 container
whose packages come from the same dated Debian snapshot as MUN OS's image
(`tools/env/Dockerfile`), without network access. The program therefore
links against the library versions a console of that MUN OS line has, and
the build does not depend on what the host has installed. `mdk env info`
prints the compiler and library versions.

### The checks

`mdk check` reads the entry and the content before a card is made:

```
E-ARCH  game is a 64-bit little-endian x86-64 program. MUN runs 64-bit AArch64 Linux programs.
        Build or export it for Linux ARM64 (aarch64); a Windows, macOS or x86-64 build must be made again.

E-LIB  game needs libcurl.so.4, which the profile linux-arm64-gl-v0 does not provide.
        The profile provides: libEGL.so.1, libGL.so.1, libSDL2-2.0.so.0, ...
        Link it into the game statically, or drop the feature that uses it. The card's content is read-only data: a library placed there cannot be loaded.
```

Each finding has a stable code, what is wrong and what to do. Every code
`mdk` can say, in each of its commands, is listed in
[docs/errors.md](docs/errors.md). The card itself is validated by MUN OS's
tool, whose own codes are listed in its
[`mun_card/errors.py`](https://github.com/Play-MUN/mun-os/blob/v0.1.0-dev.6/tools/mun-card/mun_card/errors.py) (`ERROR_CODES`), as MUN OS's
`docs/game-cards.md` says.

It ends with what a console allows the game's profile and what the project
takes of it. [The bounds a game meets on a console](docs/limits.md) lists
them all: the ones checked before a console, and the ones only a console
applies.

### Hardening

The sample, a project started from it and the client are compiled with the
options in `mk/hardening.mk`: `-fstack-protector-strong`,
`-fstack-clash-protection`, `-D_FORTIFY_SOURCE=3` (in an optimising build),
`-mbranch-protection=standard`, `-fPIE -pie` and `-Wl,-z,relro -Wl,-z,now
-Wl,-z,noexecstack`. Each is tried on the compiler first and left out if it
is refused, so the same makefile builds on another system.

`mdk check` then reads the result, not the makefile:

```
hardening position-independent executable: yes; full RELRO: yes; non-executable stack: yes;
          stack protector: yes; fortified calls: yes; branch protection: yes
```

Six properties are in the program itself. Stack-clash protection leaves no
mark there, and a program shows only that *some* function has a canary: for
those, `mdk build` keeps the compiler commands the build printed
(`build/compile-commands.json`) and `mdk check` requires every option in
every one of them.

`build.hardening` in `mun-project.toml` says which case a project is:

| Value | For | A missing property or option |
| --- | --- | --- |
| `"required"` | A program you compile yourself. The sample and `mdk new` say this | An error: `E-HARDEN`, `E-HARDEN-BUILD` |
| `"report"` (the default) | An entry you did not compile: an engine's export template, a program linked with a library built elsewhere | One warning, `W-HARDEN`. The check passes |

The second case exists because of branch protection: the linker marks a
program for BTI and PAC only when every object in it is marked, and an
engine's or a library's objects are not the developer's to rebuild.

### The card

`mdk pack` runs MUN OS's `mun-card create` and then `mun-card inspect`, and
writes `build/<name>.card.json`: the image's SHA-256, what a console reads
from it, the entry's hash and libraries, and the tool revisions; and the
card's edition, MUN OS's name for the game's content wherever it is kept,
when the MUN OS in use tells it (the releases up to v0.1.0-dev.5 do not). The same
inputs and the same e2fsprogs give the same image, byte for byte.

Both are made in a folder of the pack's own in `build/` and put in place
only once the card reads back as it was checked: a pack that is refused or
fails leaves the last image and its record as they were. The image goes
first and its record after it; if the record cannot follow, the earlier
image is brought back (`E-CARD-WRITE`). An image path held by something
other than a file, such as a folder or a link, is refused before anything
moves, and left as it is (`E-CARD-WRITE`). Two moves are not one: a computer
that stops between them can leave the new image beside the earlier record,
which names another `image_sha256`, and two packs of the same project at
once are not provided for.

If `mdk pack` cannot remove the previous image after installing the new
image and its record, the command still succeeds. The `W-CARD-CLEANUP`
warning shows where to find the previous image.

A game that writes its own save files, and does not save through the
session, says which files they are in `mun-project.toml`, with the four
keys of the card's manifest and their meanings (MUN OS's `docs/saves.md`,
"Directory saves"):

```toml
[saves]
directory = ".mygame/save"     # under the game's home
units = ["*.sav"]              # which files there are saves
checks = ["zlib"]              # how the console knows each is whole
max_bytes = 1048576
```

`mdk check` judges the declaration by MUN OS's own rule (`E-SAVES`),
`mdk pack` puts it on the card and the record repeats what a console reads
there, and `mdk sim` runs the session a console gives such a game
([below](#directory-saves-in-the-simulator)). A game made with the client
library or an engine's adapter declares none of this.

A game may offer options besides Play on its pre-screen: its own menu
(MUN OS's `docs/game-cards.md`, "The game's menu"). Each option is a table
in `mun-project.toml`, under the ID the game is started with, with the
manifest's own keys:

```toml
[menu.gallery]
label = "Gallery"
icon = "gallery"               # optional: achievements, gallery or settings

[menu.extras]
label = "Extras: más niveles"  # a colon, accents: shown as written
```

The row shows Play, then the options in the order they are written.
`mdk check` judges them by MUN OS's own rule (`E-MENU`: up to four, a
label of 1 to 24 characters, neither `play` nor `eject` as an ID); a key in
an option other than `label` and `icon` is refused (`E-PROJECT`), so that a
misspelt one is never dropped unseen. `mdk pack` hands the options to the
card tool in that order and reads them back from the image, and the record
repeats them (`card.menu`). They are part of the manifest, and so of the
game's edition: adding, removing, reordering or renaming one makes another
edition. A project that declares no menu gives the same package as before.
The MUN OS in use must have the menu: with v0.1.0-dev.5, which has none, a
project that declares one is refused (`E-MENU`) rather than packed without
its options. The console starts the game from an option with its ID in
`MUN_MENU_ENTRY`, and from Play without that variable;
`mun_get(session, MUN_FACT_MENU_ENTRY)` in C and `Mun.menu_entry` in the
Godot adapters read it.

A card may also dress the console in the game's identity while it is in: a
MUN Shape package, data that MUN OS draws with its own code (its
`docs/shape.md`). The package's folder is named in `[card]`:

```toml
shape = "shape"                # the folder that holds shape.json
```

MUN OS's `mun-card shape init <folder>` writes a template, or a copy of one
of its samples, to start from. `mdk check` judges the package with the
checker a console reads it with, and says whether a console would use all
of it, part of it or none of it; only a package used whole goes on the card
(`E-SHAPE`). With `shape_partial = true` the card is made with what is
used, and the check lists what is dropped (`W-SHAPE-PARTIAL`). `mdk pack`
judges and packs one copy of the package, made by MUN OS's own staging
(the files a card takes and no others), so an edit to the folder while it
runs reaches the next pack and not this one. MUN OS's card tool puts that
copy in the content as `mun-shape/`, a name the content itself cannot hold;
the package on the card is then compared with the copy, file by file and
byte by byte (`E-SHAPE`), and the record repeats what a console reads from
the image (`shape`).

### The simulator

`mdk sim` runs the game as a session: a copy of the entry started with no
arguments, `work/` as its home, the `MUN_*` facts, the save restored from a
card directory (`build/sim-card`), and a save socket that answers as the
console's does, with its codes and sentences.

```sh
mdk sim --container --fail no_space      # every save is refused as a full card
mdk sim --container --fail save_failed:1 # the next save is not attended; the one after is
mdk sim --container --fail closed:1      # the console closes the next save's connection unanswered
mdk sim --container --fail save_timeout:1 # the card has the next save, and no answer came: not confirmed
mdk sim --container --stop-after 5       # SIGTERM after 5 s, SIGKILL 3 s later
mdk sim --container --save-delay 2       # a slow card
mdk sim --container --hold-saves --stop-when saving   # stopped while a save is unanswered
mdk sim --container --stop-when saved    # stopped once the card holds a save
mdk sim --container --stop-when ready    # stopped once the game has created the file named in its MUN_SIM_READY_FILE
mdk sim --container --libraries          # what the game loads while it runs, and what of it the profile does not promise
mdk sim --container --screenshot build/screen.png --stop-when ready   # a profile with a display server: its own picture of the screen
mdk sim --container --no-cache           # a profile with a display server: this session has no cache
mdk sim --container --lose-display       # the same: the server goes once the game is ready; `start`: while it loads
mdk sim --container --fresh              # start with no save
mdk sim --container --as-official        # one save for every build of the game
mdk sim --container --menu-entry gallery # started from that option of the game's menu: MUN_MENU_ENTRY=gallery
```

Without `--fresh` a build finds the save its last session left: that is the
everyday command, and `--fresh` the way to start again. On a computer with
no sound card (the build environment is one) the session is given a silent
sound device, and the summary says so.

**Where the game has an edition, a build made again starts with no save when
anything in it changed**, as on a console. A console keeps the save of a
game in its library by the game's **edition**: MUN OS's name for one exact
content of a game, its version included, which `mdk pack` prints. The
simulator reads the edition of the build with MUN OS's own code and keeps
one folder for each in `build/sim-card/saves/`, `ID@EDITION`. Go back to the
earlier build and it finds its save again. The summary says which edition
ran, and names the game's other saves when the session found none; `--fresh`
gives up the save of the build it runs and no other.

**A Godot 4 or Vulkan game has no edition with v0.1.0-dev.6**, which makes
no package for its profile. All its builds then share one save and one
cache, by the ID alone (`build/sim-card/saves/ID`, `build/sim-cache/ID`),
and a build made again goes on with both. **There `--fresh` gives up that
shared save**, whichever build left it, once the game has started: copy
`build/sim-card` first to keep it. The summary says when a save is shared,
and why. The same goes for any game with a MUN OS that gives no edition at
all, such as v0.1.0-dev.5.

A console shares one save among the editions of an official title. No MUN
OS release lists official titles yet; `--as-official` keeps the save that
way here, one for every build, in the folder named with the ID alone. Use
it to go on with one save while you work, and to see that a new version
reads the save of the one before. An earlier `mdk` kept every save in that
folder: whatever it left is as it was, is never given to a build that has
an edition as its own, and `--as-official` goes on with it.

When the MUN OS in use gives the build an edition and it cannot be read,
`mdk sim` runs no session (`E-SIM-EDITION`): MUN OS's tool would refuse this
build, or a copy of it could not be made in the temporary folder, for lack
of space for instance. The message says which. Every save and cache stays as
it was, with `--fresh` too: the save kept by the ID alone is never taken for
the build's own. `--as-official`, which asks for that one, still runs the
build, with no cache.

Without `--menu-entry` a session starts as Play does, with no
`MUN_MENU_ENTRY` at all. An ID the project's menu does not declare is
refused as a console's launcher refuses it (`E-SIM-MENU`, `entry_unknown`),
before anything is touched, and so is `--env MUN_MENU_ENTRY=...`: that
variable is the console's to set, as every variable of the session is
(`HOME`, `MUN_CARD_ID`, `MUN_SAVE_SOCKET` and the others MUN OS lists;
`E-SIM-ENV`). `--env` is for the game's own. The record names the option the session
started from (`menu_entry`, null for Play); a console's launch record does
not carry it.

A profile with a display server has more that is the console's: where the
game finds the display, its graphics driver and its cache. `--env` sets no
variable of theirs (those that begin with `WAYLAND_`, `XDG_`, `VK_`,
`MESA_`, `GALLIUM_`, `LIBGL_`, `LP_`, `LVP_`, `TU_`, `FD_`, `IR3_` or
`LD_`; `E-SIM-ENV`). To try the game with another value, use
`--lab-env NAME=VALUE`: the record has it under `laboratory`, and the
summary begins by saying that this was no session a console gives.

The cache of such a game (its compiled shaders) is
`build/sim-cache/ID@EDITION`, or `build/sim-cache/ID` where it has no
edition, told as `XDG_CACHE_HOME` and kept between runs, with
`--as-official` too; `--fresh` gives up the save and not the cache. A build
of another edition starts with an empty one. A game must run without it:
`--no-cache` gives none, and neither does a folder that cannot be used,
which the summary says. The record's `cache` says whether there was one.
Every folder in `build/sim-cache/` can be removed at any time.

A game with SDL 2 in such a profile asks for the controller by itself:
`SDL_SetHint(SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS, "1")` before SDL's
start. SDL passes a controller's buttons on only while the window has the
keyboard, and with no keyboard plugged in the display server gives it to
no window. `samples/hello-vulkan` does it.

A game of any profile that finds controllers by itself, without SDL or an
engine, watches the folder `/dev/input`. udev announces a new device over
the network of the system, and a game has none: a udev monitor never tells
it of a controller that is switched on later. `mdk sim --container` gives a
session no controllers, so this is tried on a console.

Without `--language` a session tells the game no language, as the MUN OS
revision the devkit is pinned to tells none. With `--language CODE` it
tells it as a MUN OS that has languages does: `MUN_LANGUAGE=CODE`, with
`LANG` and `LANGUAGE` for the engine. `CODE` is one of the languages of
the MUN OS in use; one that tells games no language refuses the option
(`E-SIM-LANGUAGE`), and `--env` sets none of the three. The record names
the language told (`language`, null for none). The Godot adapters give it
as `Mun.language`. A console may have languages the game does not: for a
code it does not know, the game starts in one of its own, as with none.

When the game's own process ends, whatever it left running is ended as a
console ends it (SIGTERM, then SIGKILL after 3 s), and only then is the run
over: a helper the game started cannot go on writing once `mdk sim` has
returned. A save asked for once the game has stopped is refused
(`no_session`), and one the card had already taken is written: each is
decided once against the session's end, and counted once. The record's
`saves` are read once the save service has stopped (`save_service`); if it
was not seen to stop within 2 s, the count may be short, the run says so
(`E-SIM-SAVE-SERVICE`) and its status is 4. The record
says how many processes were left (`ended`); if they could not all be seen
to end, the run says so (`E-SIM-PROCESSES`) and its status is 4. The
session's display server is not the game's, and is left alone. This needs
Linux, which `--container` gives on any computer; run natively elsewhere, a
session follows the game's own process only. A Linux that does not allow it
(the process table cannot be read, or the simulator may not be handed what
the game leaves running) has the session refused before anything is
touched, the save kept even with `--fresh` (`E-SIM-PROCESSES`).

`--stop-when ready`, `--screenshot` and the front display's state `lost`
wait for the game to say that it is ready, by creating the file named in
`MUN_SIM_READY_FILE`, a variable only the simulator sets. The two Godot
samples do it at the step `ready` of `MUN_HELLO_SCRIPT`. The C sample does
not; in C it is this, once the first picture is up:

```c
const char *ready = getenv("MUN_SIM_READY_FILE");
FILE *mark = ready != NULL ? fopen(ready, "w") : NULL;
if (mark != NULL)
    fclose(mark);
```

Godot keeps the lines a game prints and writes them when it ends, unless
the project sets `application/run/flush_stdout_on_print`: a game that is
killed or crashes loses them, and what it said is missing just when it is
needed. The two Godot samples set it, so their lines arrive as they are
printed, as those of the C sample do.

The record keeps apart what the simulator saw and what the game said.
`stages` are the steps the simulator itself takes, in seconds from the
session's start, named as a console's launch record names the same steps
(MUN OS's `docs/runtime.md`): `staged` (the entry copied), `running` (the
game started) and `result` (it ended). `ready` is when the simulator saw
the game's own word, the file named in `MUN_SIM_READY_FILE` (it looks every
20 ms while the game runs), or `null`: what the game says, not a sign that
anything was on screen, and neither is a `--screenshot`, which is what the
display server held at that moment. `first_image` is the game's first
picture, told only where MUN OS's own code can tell it here. In
v0.1.0-dev.6 the launcher tells it from the buffer the display card shows;
the simulator has no such card, so `seen` is false and `why` says why.
For a profile with a display server, a MUN OS that has a compositor of its
own brings the module that tells it: the simulator builds that module from
the checkout in use and loads it in its own display server. The record
then has the picture's size and when it was presented (`game_seconds`,
from the game's start), a game that shows none in 120 s is ended with
`stop.reason` `no_image` and status 4 (`E-SIM-NO-IMAGE`). That display
server has no screen: it says that a picture came, not how soon a console
shows one. `console_reason` is, in every profile, the reason a console
would give for the end of the session, kept apart from how the game's
process ended: a game that loses its display and then crashes is
`display_lost`, with the crash in `result`. It is `null` where a console
decides by something the simulator does not see: a `linux-arm64-gl-v0` game
that is stopped was `closed_by_player` if its first picture had come, and
`cancelled` if not. `notes` are the console's codes for what it would tell of the
saves (MUN OS's `docs/saves.md`, "What the player is told"), decided by
the last save the game asked for, in the order it asked: `saved`,
`not_saved`, `save_unconfirmed`, `saved_earlier`, `no_save_asked`,
`restored_previous`, `restore_damaged` and `save_other_generation`, and for directory saves
those of their capture. As on a console, a request answered `save_busy`,
or `no_session` once the session is over, is in `saves` and decides no
note, and one still being checked is no write sent. What the simulator does not do has no stage and no
note: the launcher's checks before the dashboard stops (`no_display`,
`too_hot`), the shell stopped and restored, a card taken out or a reader
lost (`lost_after`, `not_delivered`), a launcher restarted (`not_watched`,
`unchecked`, `not_finished`) and the system button.

It does not reproduce the sandbox (user, devices, read-only system,
read-only and non-executable content, memory, task, `/dev/shm` and storage
limits), the display, sound or input devices, or a real card. In
particular, a game can write into its content in the simulator, and on a
console that fails (`EROFS`): write only in the working directory. A
console with v0.1.0-dev.6 also sets `LANG=C.UTF-8` and a few settings of
SDL and OpenAL for its own screen and sound, which the simulator leaves
out. A game that passes in it follows the
contracts; whether it runs on a console is established on a console.

#### Directory saves in the simulator

A project that declares `[saves]` gets from the same `mdk sim` the session
a console gives such a game, with nothing more to ask for:

- no save file and no save socket (`MUN_SAVE_FILE` and `MUN_SAVE_SOCKET`
  are not set);
- before the game starts, the card's save is checked whole by MUN OS's own
  rules (format, game, file names, sizes, hashes and each unit's check) and
  its units are written into `directory`; a save that fails is refused
  whole, and the previous copy is given back instead when it passes;
- once every process of the game has ended, those it left running
  included, which are ended as a console ends them (SIGTERM, then SIGKILL
  after 3 s), the directory is copied once to the card. A unit that is
  missing or incomplete keeps its last saved version, a new one that is
  incomplete is left out, files that match no pattern, links and files
  with a second name are not saved, nothing is written when nothing
  changed, and an empty save is never made. Each of these is said. A
  directory the game moved aside or replaced, itself or through a folder
  that holds it, is not the one the session watched: nothing is copied
  from it, and the card keeps what it had.

The game's result is its own and the status says it as for any game; what
became of its files is said apart. A capture that could not be taken or
written (`E-SIM-NOT-SAVED`) leaves the card as it was. A save that was put
in place on the card and then could not be confirmed (its folder could not
be synced, or it did not read back) is said to be in doubt instead: the
record has `capture.state` `unconfirmed` and the note `save_unconfirmed`,
the card may hold it, and the next session shows which. Either way the
status is 4 when the game itself ended well, and 3 when it did not.

```sh
mdk sim --container                      # play; the files are given back next time
mdk sim --container --fresh              # start from a card with no save
mdk sim --container --stop-when ready    # end it as a console does, then copy
```

What it shows, and what it does not: a console also copies the units
during the session, at every moment it can show to be a save point. That
is not simulated: a run says nothing about a power cut, a card taken out
or a save point in the middle of play, and the simulator says so before
the game starts and in the record (`directory_saves.limits`). Knowing that
every process of the game has ended needs Linux, so on another computer it
runs with `--container` (`E-SIM-SAVES` without it). What belongs to the
save service of a game that saves through the session (`--stop-when
saving` or `saved`, `--fail`, `--save-delay`, `--hold-saves`, and `--env`
for `MUN_SAVE_FILE`, `MUN_SAVE_SOCKET` or `HOME`) is refused for such a
game before anything is touched.

## Saves from C

```c
#include "mun.h"

mun_session *session;
mun_open(&session);

static char payload[MUN_SAVE_LOAD_MAX_BYTES];
size_t length;
mun_save_info info;
switch (mun_save_load(session, payload, sizeof payload, &length, &info)) {
case MUN_OK:      /* parse `payload`, a JSON object, by info.schema */ break;
case MUN_NO_SAVE: /* a new game */ break;
default:          /* unavailable or damaged: start without it */ break;
}

mun_save_result result;
if (mun_save_write(session, 1, "{\"level\":3}", 11, 25000, &result) == MUN_OK)
    show_saved();                       /* only now: the card holds it */
else
    show_not_saved(result.code);        /* "no_space", "card_removed", ... */
```

What a refusal means for the game:

| `result.code` | What happened | What to do |
| --- | --- | --- |
| `no_space`, `card_removed`, `card_mismatch`, `card_unavailable`, `save_path_unsafe`, `write_failed`, `sync_failed`, `reader_unavailable` | The card, or the reader, could not take the save. The save it held before is intact | Tell the player; the next attempt needs the card's situation to change |
| `save_failed`, `save_busy` | The console could not attend this request (it was busy with another save, or could not pass this one on). Nothing was written | Passing: say "not saved" and offer the save again at the game's next save point. Do not retry in a loop |
| `save_too_large`, `save_invalid` | The request itself | A fault in the game: fix the payload |
| `save_timeout` | The request reached the card and no answer came back within the console's 20 s. The save may or may not be on the card | Say "not confirmed", never "lost" and never "saved"; the game may ask again. `mdk sim --fail save_timeout` gives this answer at once, and the save is on the simulated card |

Two things a game does not see as a save's answer, on MUN OS
v0.1.0-dev.6:

- A session that could not be prepared ends before the game starts, with
  the launch result `prepare_failed`. The player is back in the console's
  menu; no game code runs, so there is nothing to handle, and the simulator
  does not produce it.
- The console's card service runs within a memory limit. The largest save
  a card can hold fits well inside it. If the service were ended while it
  wrote, the card keeps its last complete save, and the game is told the
  save was not made (a refusal, or a closed connection: `MUN_IO`).

A connection the console closes without answering is `MUN_IO`, and no
answer in time is `MUN_TIMEOUT`: both end the call, never a wait without
end, and both leave the outcome unknown until the next start reads the save
back.

`mun_save_write` blocks until the console answers: call it off the thread
that draws. `client/c/mun.h` documents every function, status and rule.
Compile `mun.c` into the game; there is no shared library.

The front display has a client of its own beside it, `mun_display.h` and
`mun_display.c`, experimental as the panel is
([docs/front-display.md](docs/front-display.md)).

## Layout

```
mdk                    the host tool's entry point
tools/mdk/             its source (Python, standard library only)
tools/env/             the build environment's definition
client/c/              mun.h and mun.c; the front display's mun_display.h and mun_display.c; their tests
mk/hardening.mk        the options a console program is compiled with
contracts/profiles/    what mdk checks a build against, per runtime profile
contracts/front-display.json   the front display as a game meets it (experimental)
docs/                  the guides, the error codes, the limits and the licences
samples/hello-mun/     the native sample
samples/hello-mun-godot/   the same small game as a Godot 4 project (beta)
samples/hello-mun-godot3/  the same small game as a Godot 3 project
samples/hello-vulkan/      the smallest program that draws with Vulkan 1.3, with no engine (beta)
samples/panel-ramp/        the first picture on the front display: sixteen greys and a count (experimental)
samples/panel-sonar/       a small scene for the front display that plays the same without it (experimental)
samples/panel-lock/        a lock to pick on the front display with the pad (experimental)
samples/panel-terminal/    a locked word terminal on the front display (experimental)
engines/godot/         the Godot 4 adapter, how to fetch the pinned engine, and its build for MUN (beta)
engines/godot3/        the Godot 3 adapter, and the build of the engine for MUN
tests/                 host tests; the sample's run in the environment
mun-os.lock.json       the MUN OS revision the devkit was checked against
LICENSE, LICENSES/     the licence texts; docs/licensing.md says which covers what
```

## Contributing

Fixes, tests, samples, translations and reports of what happened on your
computer are welcome: [contributing](CONTRIBUTING.md) says how a change
travels and what it must come with, and everyone taking part follows the
[code of conduct](CODE_OF_CONDUCT.md). Questions go in an issue or in the
developers' channel of the [MUN Discord](https://discord.gg/UxgExjjhxH); decisions are recorded in
issues. A security problem goes privately to the maintainer
([security](SECURITY.md)).

## Licence

Three licences, by where each part ends up ([licensing](docs/licensing.md)):

- the tools, under the [Apache License 2.0](LICENSE);
- the client a game compiles in (`client/c`), under the Apache License 2.0
  with the LLVM Exceptions, so that a game ships it with nothing to include;
- the samples, the engine add-ons and what `mdk new` copies, under
  [MIT No Attribution](LICENSES/MIT-0.txt): yours to use as you like.

The devkit is free to make, test and distribute games with. Publishing a
game as an official MUN release is a separate service with its own
agreement, and the
MUN and Play MUN names and logos are not licensed
([NAME-AND-LOGO.txt](NAME-AND-LOGO.txt)).
[docs/third-party.md](docs/third-party.md) lists what the devkit uses.
