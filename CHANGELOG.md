# Changelog

What changed in the devkit, newest first. The devkit has no numbered
release yet: an entry is what reached `dev`, and through it `main`. What
state each part is in (available, beta, not yet seen on a console) is in
the README's [status](README.md#status).

## Unreleased

Compatible with MUN OS v0.1.0-dev.6. The devkit's own version numbers start
with its first release.

### Engines

- **Godot 3** (`engines/godot3`): a GDScript adapter that gives a game
  the session's facts, the save the console restored and acknowledged
  saves, and the MUN build of the engine: the FRT release that
  `engine.pin` names, built from its pinned sources with a stream for UNIX
  sockets, the game's pack taken from the card's content and the devkit's
  hardening.
  `samples/hello-mun-godot3` builds, passes the checks, packs into a game
  package (`NAME.mun`), and saves and restores in the simulator.
- **Godot 4.7.2, beta** (`engines/godot`): the MUN build of the engine,
  from the release's own source archive, with the game's pack taken from
  the card's content, SIGTERM as the engine's own quit, a fix for an exit
  that never ended under Wayland, and the devkit's hardening. The sample is
  a project with an export preset, and `mdk build` exports its pack with the
  pinned editor. A Godot 4 game needs a display server, so the sample names
  the beta profile below and no package of the game is made for it.
- **`Mun.language`** in both Godot adapters: the console's language as
  the console told it (`MUN_LANGUAGE`), a code of two lowercase letters,
  or empty when none was told or what was told is not such a code. Read
  once, as the game starts. The samples print it with the session's
  facts.
- **Godot 4, a game's own engine**: `engines/godot/template/build.sh --out
  DIR` builds an engine for one game with the standard recipe, its options,
  hardening and environment, plus what the game gives: engine modules
  (`--modules`), fixes to the engine (`--patches`) and switches that take
  engine features in or out (`--option`). It goes to the game's own folder
  and is built in a volume of its own. The record lists every input with
  its SHA-256; `--verify --copy-to FILE` takes the engine for the game only
  if its record names these sources and its bytes are the ones the record
  names, and checks the copy again. Without `--out` the standard build is
  as it was; its record gains the same list of inputs.
- **Godot 4, how a game ends**: the engine module is the one handler of a
  console's stop and bounds every end. 2.5 s after a stop or the game's
  own `Mun.quit(status)`, a process still there is ended with status 70,
  so a forced end is told apart from a clean one and comes before the
  console's kill. `Mun.stop_requested`, `Mun.stop_hold()` and
  `Mun.stop_release()` let a game finish a pending save first (1 s at
  most). A module that cannot set up its handler or the bound says so at
  start, and `Mun.stop_is_handled()` and `Mun.stop_is_bounded()` tell the
  game.
- **Godot 4, two exports, the same bytes**: the guide says what makes two
  exports of a project give the same pack (scenes saved by the pinned
  editor, with their nodes' `unique_id`; the `*.uid` and `*.import` files
  kept in Git). The sample's scene now carries its
  node's identifier, so two fresh exports of it give the same pack, and a
  test checks it.
- **Godot 4, the same pack for a project with 3D models**: Godot 4.7.2
  gives the nodes of a scene it imports from a glTF, GLB, FBX, Collada or
  OBJ file new, random identifiers at every import, and the export copies
  them into the scenes that inherit from it or change it. For a project
  with such files, `export-pack.sh` imports its copy, then writes each
  imported scene again, in an editor session of its own with an editor
  plugin of the devkit's, with identifiers derived from the source file's
  path and the node's path, and exports. Two exports give the same pack.
  The game's folder and the editor are not changed, the project's own
  editor plugins take part in the import as before, a file the editor
  cannot import is said and exported as the editor leaves it, and a
  project without models is exported as before. If the search for such
  files fails, so does the export, and an earlier pack stays as it was:
  that failure was taken for a project without models, whose scenes then
  got random identifiers again.
- **Godot 4 export filters.** The export step creates files in name
  order before the editor applies its filters. This made repeated exports
  identical in our tests. Directory order can still vary across file
  systems. Rebuilding a project may also change the order of entries in
  the editor's UID cache. If the pack changes, an edition-based save
  stays with the earlier edition. Keep the earlier build to use it.
- **Godot 4, the export never writes into the project**: `export-pack.sh`
  refuses an output inside the project, or the same file or folder as one
  of it under another name (`..`, a link, a folder the project links to),
  before it makes, writes or removes anything. The pack takes the output's
  name only once it is whole and checked: an export that fails leaves an
  earlier pack as it was, and ends with a status other than 0.
- `samples/hello-vulkan`, beta: the smallest program that draws with
  Vulkan 1.3, with no engine. It writes on the screen what it is and how to
  leave it, and leaves with the controller's B or with Escape. It asks SDL
  for the controller's buttons with no keyboard plugged in, which SDL 2
  otherwise keeps from a window of a display server.
- **Godot 4, the shaders it compiles kept between sessions**: when the
  console names a cache for the game in `XDG_CACHE_HOME`, the MUN build
  keeps its shader cache in its `godot` folder, so a later start loads
  what an earlier one compiled; without it, `user://` as before. A cache
  it cannot use is said at start. The pipeline cache stays in `user://`.
- **Godot 4, a save or an answer of the wrong types**: the adapter looks
  at each value's type before it compares it, as the Godot 3 adapter does.
  A save whose `format` is not text is damaged, an answer whose `type` is
  not text is a protocol error, and a confirmed save whose `bytes` is not a
  whole number from 0 to 2^30 is still a save, of 0 bytes. Until now the
  first two were script errors that left the game with no status, and
  `bytes` 7.5 read as 7.

### Starting a project

- A new project names no size for its package (`card.size_mib`): MUN OS's
  card tool chooses it. From v0.1.0-dev.6 that tool fits the image to the
  game and keeps room for its saves, which it does not check for a size
  the project gives. A project that names a size keeps it.

- `mdk new NAME --engine c|godot3|godot4` copies that engine's sample under
  the project's name. What it prints next is the whole first run, each
  command working as printed. It never replaces what is already in the
  folder, and a creation that failed can be run again.
- [Your first MUN game](docs/first-game.md), also in Spanish: one page from
  an empty folder to a game that saves and restores, in C, with Godot 3 or
  with Godot 4.
- A C game's build for the developer's own computer, `make host` (and
  `make test`), goes into `build-host/`, apart from `build/`, which holds
  only what the console gets: neither program replaces the other, in
  either order. Before, `make host` wrote the same `build/NAME` as the
  console's build, so whichever came first could be kept by the other as
  up to date. A project from `mdk new` has the line in its README and
  `build-host/` in its `.gitignore`.
- The `.gitignore` of a new Godot 4 game names `.local/`, where the guide
  has a game's own build of the engine go. The Godot 3 sample draws its
  count in figures of its own, sharp at the console's size; it was the
  engine's small built-in font enlarged, a blur cut at the edges.

### Checks

- **Input mdk does not trust** (SECURITY.md):
  - `mdk build` and `mdk pack` write only into a `build/` that is a folder
    of the project's own (`E-OUTPUT` otherwise). The build's log, its
    compile commands and its record are written beside and renamed into
    place, so a link the build left at one of those names is replaced,
    never written through to a file outside the project.
  - The entry's tables are read once per name and within a bound
    (16 MiB of names): a symbol table whose entries all name one long
    string no longer makes `mdk check` hold some hundred times the file's
    size, and a file beyond the bound is a damaged one (`E-NOT-ELF`). Of a
    program's required versions, only those written as the GNU toolchain
    writes them (`GLIBC_2.17`) say which glibc it needs: a name such as
    `GLIBC_2..5` no longer ends `mdk check` with a traceback.
  - `card.profile` names one of the devkit's profile records, never a
    path to another file (`E-PROFILE`), and `build.content` and
    `card.cover` are strings (`E-PROJECT`), where either ended in a
    traceback.
- **A profile promises what the MUN OS in use lists.** `mdk check` and
  `mdk sim --libraries` keep of the devkit's record of a profile only the
  libraries and packages that MUN OS's list of the profile's packages
  names (`services/mun-launchd/deploy/runtime-NAME.packages`): a library
  a later MUN OS adds is not taken as promised by an earlier one, and a
  game checked with an earlier MUN OS is judged as that one's consoles
  would judge it. The GL profile's record knows OpenGL ES
  (`libGLESv2.so.2`, package `libgles2`), udev's library
  (`libudev.so.1`, `libudev1`) and the drivers the GL libraries load
  (`libgl1-mesa-dri`). A MUN OS checkout without the list is refused
  (`E-OS-TOOLS`); with `--container` the list is read where MUN OS keeps
  it, read-only.
- **An engine built before the devkit changed is said to be one**
  (`W-ENGINE-STALE`). The engine is built once, and an updated devkit went
  on using it without a word: a game asked for something its engine did not
  have, and nothing said why. `mdk build`, `check`, `pack` and `sim` now
  compare the engine's record with the devkit's sources, and name what
  changed and the commands that build it again. The Godot 3 build's record
  has the list it needs for that, as the Godot 4 one had; an engine whose
  record does not have it is said to be of an earlier devkit.
- `mdk pack` on a computer without e2fsprogs says which program is missing
  and how to install it (`E-PACK-TOOLS`), before anything is checked; so
  does `mdk doctor`. It was told in the card tool's own words, as a refusal
  to make the image.
- The engines' `build.sh` say that the container runtime is not running
  when it is not (`E-ENV-RUNTIME`), where they asked for an environment
  that was already built, and say it before anything is fetched.
- `E-PROFILE` lists the beta profile apart from the ones a console
  implements.
- `--option module_NAME_enabled` of a game's own Godot 4 engine is refused
  when neither the engine nor the game has that module: the engine's build
  takes any name without a word.
- **The Godot 4 engine's compile commands.** The recipe leaves beside the
  engine `compile-commands-<name>.json`: the command of every object in
  it, from the engine build's own compilation database, naming the engine
  by its SHA-256, which the record also lists. `--verify --copy-to` checks
  them and copies them with the engine to `compile-commands.json`, and the
  sample copies them to `build/`. `mdk check` reads them beside the entry,
  also in a folder of `build/` of a game's own, or in `build/`, and judges
  them as it judges a C game's, only for the program they name: a Godot 4 game whose engine
  carries the devkit's options on every command no longer gets
  `W-HARDEN-BUILD`, and commands that name another program are said
  instead of judged. An engine built before this has no commands, and
  `--verify` asks for it to be built again.
- Directory saves (`[saves]`, `E-SAVES`) and a MUN Shape package
  (`card.shape`, `E-SHAPE`, `W-SHAPE-PARTIAL`) are judged by MUN OS's own
  rules.
- A card version longer than the MUN OS in use allows fails the check.
- `mdk check` also judges what `mdk pack` would otherwise be the first to
  refuse: the package's name (`E-PACKAGE-NAME`), the content's depth, entries
  and paths against the bounds MUN OS states (`E-CONTENT-BOUNDS`), and
  `card.size_mib`, a whole number of MiB no less than MUN OS's minimum
  (`E-PROJECT`): `true` or a number in quotes is refused, where it was
  passed over.
- `mdk check` ends with the bounds a console gives the game's profile: the
  entry's, what its copy leaves of the launch store, and the memory, tasks
  and `/dev/shm` of a session, which only a console applies. A profile's
  record now has the launch store's size and the session's `/dev/shm`.
  [docs/limits.md](docs/limits.md) lists every bound and who tells of it.
- The largest entry and the launch store are the ones the MUN OS in use
  states, read from the files where that revision sets them; the record's
  figures serve a copy of MUN OS that does not bring those files. A
  revision with another maximum is followed without a change to the devkit,
  and one changed since the checkout's commit makes it differ from the pin.
  They are read from the text of those files, which are never run: one that
  is not a single number, one without the other, or a store with no room
  beside the largest entry is refused (`E-OS-TOOLS`).
- A damaged project lock is refused, not taken for a program in C.
- Every code `mdk` can say is listed in [docs/errors.md](docs/errors.md).
- A runtime profile is one record in `contracts/profiles/`, which also says
  its stage, the packages it promises and the environment of a session.
- A beta profile, `linux-arm64-wayland-v0`: a display server and Vulkan
  1.3, which no released MUN OS has yet. A project can be built and checked
  against it (`W-PROFILE-BETA`). It promises Wayland, Vulkan, SDL2 and
  OpenAL, and no OpenGL.

### Cards

- A game's own menu: options besides Play, declared in `mun-project.toml`
  as the manifest declares them (`[menu.ID]` with `label` and, if any,
  `icon`). `mdk check` judges them by MUN OS's rule (`E-MENU`), `mdk pack`
  writes them in their order through MUN OS's card tool, reads them back
  and records them, and `mdk sim --menu-entry ID` starts the game from one
  with `MUN_MENU_ENTRY` set, as a console does; without it the session
  starts as Play, with no such variable. An option the project does not
  declare, and `--env MUN_MENU_ENTRY`, are refused (`E-SIM-MENU`). With
  v0.1.0-dev.5, which has no menu, a project that declares one is refused,
  never packed without it. A project without a menu packs as before.
- The devkit's pages, the samples' screens and the client's header call a
  game by its title and its file by what it is (the game package
  `NAME.mun`, or with v0.1.0-dev.5 the image `NAME.img`), and no longer use
  the earlier product names; the samples say "PROGRESS SAVED" and
  "PROGRESS RESTORED". The technical names stay: `[card]`, `MUN_CARD_ID`, `mun-card`, `NAME.card.json` and the
  error codes.
- The record carries the card's edition when the MUN OS in use gives one.
- A project's directory saves and its Shape package go on the card. The
  Shape package is the copy that was checked, compared byte for byte on the
  image.
- A pack that is refused or fails leaves the last image and its record as
  they were (`E-CARD-WRITE` when the record cannot follow the image). An
  image path held by a folder or a link is refused before anything moves,
  and left as it is (`E-CARD-WRITE`).
- If cleanup fails after the new image and its record are in place,
  `mdk pack` succeeds and reports the previous image's path (`W-CARD-CLEANUP`).
- `mdk pack` makes no package for a beta profile (`E-PROFILE-BETA`).
- `mdk pack --json` answers on standard output with one JSON object for a
  tool that goes on from the pack (`mdk-pack-result/1`): `made`, with the
  package's name, size and SHA-256 and its record's, or `failed`, with the
  error that left the last package as it was. What a person reads goes to
  standard error. A tool takes a package only from status 0 and a whole
  `made`.
- With a MUN OS whose card tool writes game packages, `mdk pack` makes
  `build/NAME.mun`, the file a console reads from its library, and the
  record names it. A project name the console's rule refuses is refused
  before anything is written, with one that would do (`E-PACKAGE-NAME`).
  With v0.1.0-dev.5 it makes the disk image `build/NAME.img`, the same bytes
  as before. `mdk new` prints, and writes in the project's README, the file
  of the MUN OS in use. A project packed with one revision and then with the
  other keeps one image: the earlier file of the other kind is removed once
  the new pair is in place, only if it is still, as it is removed, the file
  the earlier record names, with its bytes. One that changed meanwhile
  stays, under its name or, when the name is taken again, in
  `build/.mdk-previous-*` (`W-CARD-CLEANUP`); an earlier record that cannot
  be read with certainty removes nothing.
- `mdk pack` reads the image back as a console would, and refuses one that
  is not the game it asked for: another kind than a game, not runnable,
  another identity, version or profile, or an entry that is not the
  checked build, byte for byte (`E-CARD-INVALID`). The last image and its
  record stay as they were.

### The front display (experimental)

- A project can say that its game uses the console's front display, as
  MUN OS's manifest does: `[front_display]` with `api = "mun-display/1"`.
  `mdk check` judges it by MUN OS's own rule and names the panel; `mdk
  pack` carries it into the package and requires that a console read the
  same API back; the record has it as `card.front_display`. An API MUN OS
  does not know and a key other than `api` are refused
  (`E-FRONT-DISPLAY`): a console would ignore both without a word. The
  declaration is part of the game's edition. A project without the table
  is packed exactly as before, and v0.1.0-dev.5, which has no panel,
  refuses one with it ([docs/front-display.md](docs/front-display.md)).
- `mdk sim` gives a game that declares the panel a simulated one, held by
  the tests to MUN OS's own service message by message. `--front-display
  DIR` writes the pictures the game sends as PNG files, with enlarged
  copies, in a folder of each run's own inside the project
  (`DIR/run-0001`, ...), and never removes or replaces a file; `--front-display-state` runs the session with the panel
  `absent`, `busy`, `lost` or `asleep`; the run reports what the panel
  took, what a console would have dropped and what can have been shown at
  the panel's rate. It needs Linux (`--container` on macOS): elsewhere the
  game runs without a panel and is told why, and asking for one is refused
  (`E-SIM-FRONT-DISPLAY`).
- A C client for the panel, `client/c/mun_display.h` and `mun_display.c`,
  written from MUN OS's contract and compiled into the game like `mun.c`:
  `mun_display_open`, `mun_display_show` (one byte a pixel),
  `mun_display_show_levels` (the panel's own layout), `mun_display_clear`,
  `mun_display_rate`, `mun_display_close`. Every call is safe with no
  panel, none waits after the open, and a second open in a session gets no
  panel and leaves the first unharmed. `mun.h` gains the status `MUN_BUSY`
  for it (a picture dropped by a panel that is not keeping up); no other
  status changes its value.
- The client's header said that the console takes a game's picture down
  at `mun_display_close()`. It does not: a picture stays until its expiry,
  a clear or the end of the session, as in MUN OS and the simulator. Clear
  first to take it down at once.
- Godot 4: `Mun.front_display()` in the adapter, with `open()`,
  `show(picture, expiry_ms)`, `show_levels(frame, expiry_ms)`, `clear()`,
  `rate()` and `close()`, each answering a word (`"ok"`, `"busy"`,
  `"unavailable"`, ...). In the MUN build it is the engine class
  `MunFrontDisplay`, the C client above compiled into the engine's module;
  the build records the client's files among its inputs. On another engine
  build it is a stand-in with the same checks that answers `"unavailable"`.
- Godot 3: the same `Mun.front_display()` in its adapter, with the client
  compiled into the MUN build's module as the engine class
  `MunFrontDisplay`, and the same stand-in with FRT's own build. The
  build's record lists the client's files with the module's.
- `samples/panel-ramp`: the panel's sixteen levels and a count of seconds,
  the first picture to put on it, with each level's number and value on the
  main screen.
- `samples/panel-sonar`: a sweeping beam, pings and contacts, drawn on
  the panel and on the main screen from one game that moves in fixed
  steps and plays the same with no panel. Its rules have their own test
  (`make test`); its drawing on the main screen has not been tried on a
  console yet.
- `samples/panel-lock` and `samples/panel-terminal`: two scenes the
  player answers with the pad. A lock to pick, which opens once and
  turns the next lock only for a new press, lets go when the game loses
  the player, and can be turned with a press instead of a hold and aimed
  slower; and a terminal of eight words whose guesses are scored by the
  letters in place, where a word tried again costs nothing and four
  different wrong ones lock it. Each has its rules' own test
  (`make test`), plays in the console's language (`MUN_LANGUAGE`, English
  without it) or in the one a check chooses, and goes on on the main
  screen when the panel goes mid-play; their drawing on the main screen
  has not been tried on a console yet.
- `docs/compatibility.md` says what the checks establish about the front
  display and what only a console can show.
- The guide's Godot 3 example draws in a cleared picture and takes back the
  array its function returns: as it was, it sent the panel whatever the
  memory held.

### Simulator

- **`--env` is for the game's own variables.** A variable the session
  sets (`HOME`, `MUN_CARD_ID`, `MUN_SESSION`, `MUN_SAVE_SOCKET`,
  `MUN_DISPLAY_SOCKET` and the rest of MUN OS's list) is refused with
  `E-SIM-ENV` before the save is touched or a game starts, and
  `MUN_MENU_ENTRY` with the menu's own `E-SIM-MENU`: until now a run could
  replace one, and a game could pass with a session no console would give
  it. A game's variables pass as before, whatever their names
  (`MUN_HELLO_SCRIPT`).
- `MUN_LANGUAGE`, the console's language as MUN OS tells it to games, is
  the session's too: `--env MUN_LANGUAGE=...` is refused with
  `E-SIM-ENV`, so a run cannot pass a language of its own off as the
  console's.
- **`--language CODE`** tells the game the console's language as a MUN OS
  that has languages tells it: `MUN_LANGUAGE`, with `LANG` and `LANGUAGE`
  for the engine, and `language` in the record. The codes are those of the
  MUN OS in use, read from its launcher's table without running it; a MUN
  OS that tells games no language, as the revision the devkit is pinned
  to, refuses the option (`E-SIM-LANGUAGE`). `--env` now refuses `LANG`
  and `LANGUAGE` too. With `--container`, the launcher is given to the
  environment read-only, and the lock records its SHA-256.
- A temporary folder whose path is too long for the session's save socket
  is said as an error with what to do (`E-SIM-TEMPORARY`), where `mdk sim`
  ended in a traceback.
- **Ctrl-C stops the game as a console does.** The game and the session's
  display server run in a session of their own, as a console starts a
  game, so the terminal's Ctrl-C reaches `mdk` alone. It stops the game
  with SIGTERM, and SIGKILL after the 3 s grace period, still gives the
  record (`stop.reason` `interrupted`, `stop.interrupt` the signal) and
  ends with 128 + the signal's number (130). SIGTERM sent to `mdk` and a
  terminal closed under it are taken the same way. Stopped before the game
  starts, no session is run and the save is as it was (`E-INTERRUPTED`).
  With `--container` the signal is passed to the simulator inside and the
  record comes out. Until now `mdk sim` ended in a traceback with no
  record, and with `--container` an interrupt sent to `mdk` alone left the
  container running.
- **An end after a stop is told from a failure of the game's own.** A game
  that ends with a status other than 0, or a signal, is said to have done
  so "by itself: no stop was asked", or "after the stop it was asked for":
  the record keeps its status as it was, beside `stop`. The Godot
  engine's guide says what a stop during loading costs (the forced end,
  70, while the main thread is held) and how the three are told apart in
  the record and on a console.
- `--stop-when ready` stops a session once the game has created the file
  named in `MUN_SIM_READY_FILE`.
- **A `--stop-when` whose moment never came is no success.** `mdk sim`
  ended with 0 when the game left, or `--timeout` stopped it, before it
  saved or said it was ready. It now ends with 4 (3 if the game failed),
  says `E-SIM-NOT-DONE`, and records it in `stop_when`, apart from the
  game's own result, which is kept.
- **`--fail save_timeout`**: the answer a console gives when its card said
  nothing in time. The simulated card has the save, the game is told it was
  not confirmed, and the session's note is `save_unconfirmed`: a game that
  takes the answer for a loss meets that save at its next start.
  `--stop-when saved` counts that save, for it is on the card, and the
  summary says what was written apart from what the game was told. A save
  the card refused keeps its own cause.
- What a session is given back, and its notes, follow MUN OS's services in
  three cases more: a previous copy in UTF-16, or nested past the
  envelope's bound, is not given back; and a request line over the limit is
  answered without counting as a save the game asked for.
- The front display's `shown_at_most` follows the rule of the console's
  player: the first picture at once, and the newest one at each slot after
  it. It counted one a slot of the clock, and could give fewer than a
  console shows: two different frames sent together are two pictures.
- A game that said it was ready just as the simulator looked could be
  stopped by `--stop-when ready` before what that word asks for was done:
  the picture of `--screenshot`, the loss of `--lose-display`, or the front
  display's `lost` state. The run then failed with `E-SIM-SCREENSHOT` or
  `E-SIM-NOT-DONE` although the game had done everything right. The
  simulator now looks once a round, for both.
- `--libraries` reports what the game loads while it runs, and what of it
  the profile does not promise (`W-LIB-LOADED`).
- A library the loader names by a relative path is no longer matched to a
  system package by its name: its owner cannot be verified, and
  `--libraries` says so (`W-LIB-UNPLACED`).
- A profile with a display server gets one (Weston, with no screen), and
  `--screenshot FILE` writes the server's own picture once the game says it
  is ready.
- **A save and a cache for each edition, as on a console.** The simulator
  kept one save and one cache for a game, whatever its build, and a console
  keeps them by edition: a rebuilt game went on with the earlier build's
  save here and started with none there. The simulator now reads the
  edition of the build with MUN OS's own code, before there is any package,
  and keeps `ID@EDITION` folders in `build/sim-card/saves` and
  `build/sim-cache`. Another build starts with no save and no cache, and
  going back finds each again. The record has the edition (`edition`), and
  the summary names the saves a session did not use. `--fresh` gives up
  the save of the build it runs and no other. **What an earlier `mdk` kept
  under the ID alone is left as it was**: `--as-official`, new, goes on with
  it, one save for every build, as a console keeps an official title's.
  **Where the MUN OS in use gives a game no edition, as v0.1.0-dev.6 gives
  none to a Godot 4 or Vulkan game, its builds go on sharing one save and
  one cache by the ID**, and `--fresh` gives up that save for all of them.
  When the MUN OS in use gives a build an edition and it cannot be read (its
  tool refuses the build, no space for the copy it is read from), no session
  is run (`E-SIM-EDITION`) and no save or cache is touched, unless
  `--as-official` asks for the one by the ID.
- `console_reason`, the reason a console would give for the end of a
  session, is in the record of every profile, and `null` where it depends
  on a picture the simulator does not see. A game that ends by itself after
  its display was lost is `display_lost`, as on a console, whatever signal
  it ended by.
- `--lose-display start` takes the display server away while the game loads.
  With either form a game has 2 s to end in its own way before it is
  stopped, as long as a console may take to notice.
- The Godot samples set `application/run/flush_stdout_on_print`: what a game
  prints is no longer lost when it is killed or crashes. Their packs, and so
  their editions, are others.
- `E-SIZE` gives both sizes in bytes as well: one byte over the limit read
  the same in MiB as the limit itself.
- A game of a profile with a display server has a cache of its own in
  `XDG_CACHE_HOME`, kept from one run to the
  next and through `--fresh`, which gives up the save only. Until now each
  session had one that went with it. `--no-cache` gives none, and neither
  does a folder that cannot be used: the driver is then kept from writing
  one in the game's own folder.
- **A game's first picture, told by MUN OS's own module.** For a profile
  with a display server, and with a MUN OS that has a compositor of its own,
  the simulator builds that compositor's module from the checkout in use,
  loads it in the session's display server and records what it reports
  (`first_image`). A game that shows none in 120 s is ended with the reason
  `no_image` (`E-SIM-NO-IMAGE`, status 4), and `console_reason` is the
  reason a console would give for the end of the session. The pinned MUN OS
  has no such module, and the record says that nothing tells it.
- **A session with a display server has a console's terms.** The game is
  told the display by its absolute path and has a folder of its own for
  `XDG_RUNTIME_DIR`, never the server's; and `--env` no longer sets a
  variable of the display, the graphics driver, the loader or the cache
  (`E-SIM-ENV`): a run with another driver read as a console's.
  `--lab-env NAME=VALUE` sets them for a trial, and the record and the
  summary say that it was one.
- `--libraries` tells the simulator's software driver, and what it brings,
  apart from what the game loads.
- The SDK environment has the headers of Weston's library and `pkg-config`,
  with which that module is built. It is another image: run `mdk env build`,
  then build the engines again (`W-ENGINE-STALE` says so). The compiler and
  the libraries a game is built with are the same versions.
- A computer with no sound card gives the session a silent sound device.
- Directory saves: the card's save is checked and written into the game's
  directory before it starts, and the directory is copied to the card once,
  when every process of the game has ended.
- On Linux a session ends with every process of its game, and a Linux that
  cannot follow them has the session refused before anything is touched. A
  save asked for once the game has stopped is refused (`no_session`), and
  the record's saves are read once the save service has stopped.
- The record keeps apart the steps the simulator took (`stages`), the
  game's own word that it is ready (`ready`) and the notes a console would
  give of the saves (`notes`).
- `--fresh` gives up the earlier save only once the game has started, and
  says so when the save cannot be set aside.
- `mdk sim --help` and `docs/errors.md` name every reason a session that
  ended well still ends with status 4.
- A line of the save protocol is read to the length a console reads, its
  newline counted: one byte longer, which a console does not read, was
  read.
- A previous copy of the save that a console could not have written, with
  text UTF-8 cannot carry (a lone surrogate written as a JSON escape), is
  not offered, as a console does not offer it. Until now the simulator
  ended in a traceback.

### C client

- `MUN_FACT_MENU_ENTRY`: the option of the game's menu the player chose,
  absent for Play. Added after the other facts, which keep their values;
  `MUN_CLIENT_VERSION` is `0x000300`. The Godot adapters have it as
  `menu_entry`.
- A save, a payload or an answer whose strings are not UTF-8 text is
  refused, each with the client's own status (`client/c/mun.h`). The
  functions and their types are unchanged; a game has the new behaviour
  once it is built with the new `mun.c`.
- A payload nested deeper than 63 levels is refused by `mun_save_write`
  with `MUN_ARGUMENT`, and nothing is sent: the request carries the payload
  one level down, and a console reads a request to 64 levels and does not
  answer a deeper one. Until now such a save waited its whole time and
  ended in `MUN_TIMEOUT`.
- A NUL byte after a backslash in a string is no longer read as an escape,
  which JSON does not have: `mun_save_write` refuses such a payload with
  `MUN_ARGUMENT`, and `mun_json_int` reads such text as `MUN_DAMAGED`. As
  above, a game has both once it is built with the new `mun.c`.

### MUN OS

- `mdk os reference` records a revision of MUN OS that is not released, on
  one computer, and `MDK_OS_REFERENCE=development` checks against it as
  strictly as against the published pin. The checkout to read is named
  apart, with `--mun-os` or `MUN_OS_DIR`.
- A MUN OS checkout with a change not committed in anything `mdk` reads (its
  card tool, the profiles' lists, the launcher's files, the bounds of an
  entry, the compositor's sources) is not taken for the revision of its
  commit: strict mode refuses it (`E-OS-PIN`), `mdk os reference` does not
  record it (`E-OS-REFERENCE`), and elsewhere it is a warning.
- The devkit is checked against MUN OS v0.1.0-dev.6, a development
  preview MUN OS released (`911d927e8f4a`, `mun-os.lock.json`). Its card
  tool writes game packages, fits a package's size to the content with
  room for the saves when the project names none, states the bounds of a
  content's tree, which `mdk check` now applies, and reads every file name
  back exactly, quotation marks included. Its GL profile promises OpenGL
  ES (`libgles2`) and udev's library (`libudev1`), which SDL opens at run
  time for Godot 3's renderer and for input devices; the profile record
  maps both, and against an earlier revision, whose list lacks them,
  `mdk sim --libraries` still reports them as not promised. The simulator
  repeats that console's sentences for a save it refuses or a damaged one:
  it now says "tarjeta" where v0.1.0-dev.5 used the earlier name of the
  medium. The codes are unchanged.
- `mdk doctor` and `mdk os` name the MUN OS revision they find by its exact
  tag, or by its commit when no tag names it.
- The README and the guides link MUN OS's pages as v0.1.0-dev.6 states
  them, the library's among them. The README says how to try a game in
  MUN OS's virtual console with either revision, and on a console whose
  library is enabled: there the save is kept by the package's edition, so
  a package whose game changed starts without saves.

### Documentation

- [Moving a game to a newer devkit](docs/upgrading.md), also in Spanish:
  what to update, what makes another edition, what becomes of the saves,
  and how to go back with nothing of the developer's lost.
- What a console has shown of the devkit, with the versions it was: a
  Godot 3 game drawn, saved and restored on one
  ([compatibility](docs/compatibility.md#what-a-console-has-shown)).
- `save_timeout` is told apart from a refusal, in the README, `mun.h` and
  both Godot adapters: the save may or may not be on the card.
- A session's content can be written in the simulator and not on a console;
  the saves of a virtual console's card are inside its image; how a game
  written in C says that it is ready.

### Development

- mypy 1.19.1, the last release that runs on Python 3.9, joins the
  analysers, pinned by hash, and checks `mdk` for Python 3.9 with its
  default rules (`mypy.ini`): `make analyse` and the static tests fail on
  any finding. What it found is fixed in the code, with no line marked: the
  types now say that a save may be missing, that a request may be answered
  by closing its connection, that a game which saves by directory has no
  save service, and what an option of the menu holds. MUN OS's card
  package, imported from the checkout in use, is read as untyped.
- ruff joins bandit and pyflakes, pinned by hash. The C client's tests need
  the address and undefined-behaviour sanitizers.
- The journey's check that the same sources give the same program and
  the same package builds in two clean folders and compares them, with a
  control that must differ. Before, it built again in the same folder,
  where make found nothing to do.
- The Godot 3 waits that have a limit, the module's blocking read and the
  adapter's save, are checked across the moment the engine's 32-bit count
  of milliseconds starts again, 49.7 days after it started: with the engine
  games ship, and its clock moved forward for the test by a library loaded
  into it.
- The full check runs with both engines built from their verified sources
  in the same run, each in a job of its own, so what it runs is what the
  revision builds.
