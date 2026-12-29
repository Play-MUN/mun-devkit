# Compatibility with MUN OS

**English** · [Español](compatibility.es.md)

**MUN Devkit — Compatible with MUN OS v0.1.0-dev.6**

Which MUN OS the devkit works with, what changes with each, and what each
of its steps does and does not establish. The state of each part of the
devkit is in the README's [status](../README.md#status).

## The MUN OS in use

`mdk` takes the card format, its validator, the save rules and the card
tool from a MUN OS checkout and reimplements none of them. So what a
command does follows the MUN OS it finds, and `mdk` says which one that is
at each run.

| MUN OS | How the devkit treats it |
| --- | --- |
| The revision in `mun-os.lock.json` (v0.1.0-dev.6, a development preview) | The reference: every pull request's checks run against it, strictly |
| A later revision of MUN OS's `dev` | Works when its tools read as the devkit expects; `mdk` says that it differs from the pin. To hold a computer to one such revision as strictly as to the pin, see [another revision of MUN OS](../README.md#another-revision-of-mun-os) |
| v0.1.0-dev.5 (released) | Still packed for, with what that release has: see below |

What a game gets from each:

| | v0.1.0-dev.5 | the pinned revision |
| --- | --- | --- |
| What `mdk pack` writes | the disk image `NAME.img` | the game package `NAME.mun` |
| The game's edition in the record | none: that release names none | yes |
| A size left out of the project | MUN OS's default, 64 MiB | fitted to the content, with room for the saves |
| A game's own menu (`[menu.ID]`) | refused (`E-MENU`): that release has none | yes |
| Directory saves (`[saves]`) | yes | yes |
| The content's depth, entries and paths checked by `mdk check` | not stated by that MUN OS, so not checked | checked (`E-CONTENT-BOUNDS`) |
| Quotation marks in a file's name | packed | packed, and read back name by name |
| The front display (`[front_display]`, experimental) | refused (`E-FRONT-DISPLAY`): that release has none | declared, checked, packed and simulated ([more](front-display.md)); the simulated panel needs Linux (`--container`) |

A package made with one MUN OS is for consoles that run it or a later
one. A project is not tied to one: the same `mun-project.toml` packs with
each, and the record beside the package says which made it.

## What each step establishes

| Step | Establishes | Does not |
| --- | --- | --- |
| `mdk check` | The entry is a program a console can start, links only what its profile promises, and the project's description passes MUN OS's own rules | Anything about how the game runs |
| `mdk pack` | MUN OS's tool made the package, read it back whole, and a console would accept it; the record describes those very bytes | That the package was started on a console |
| `mdk sim` | The game follows the session's contracts: its arguments and folders, saving and restoring, the menu option it was started with, how it ends | The console's sandbox, its memory and task bounds, its devices, its storage, the first picture on a screen ([the bounds](limits.md)) |
| `mdk sim --container` | The same, with the libraries of the SDK environment and, for a beta profile, a display server and a software renderer | The console's GPU, its driver or its speed |
| A console | Everything else | |

## Contract by contract

Against v0.1.0-dev.6. *The same* means MUN OS's own code decides it here,
or the devkit's was run beside MUN OS's with the same input and answered
alike. *In part* is a difference of the simulator to know about. *Needs a
console* is what nothing here can show.

| Contract | The same | In part | Needs a console |
| --- | --- | --- | --- |
| The package `NAME.mun`: its format and validation | All of it: MUN OS's tool makes it, reads it back and judges it | — | — |
| Identity, edition and version | The ID, the version's rule and the edition, which is the one a console gives. The simulator keeps saves and caches by edition, as a console's library does | An official title's one save for all its editions only when asked for (`--as-official`) | — |
| Size and content bounds | The automatic size, the content's depth, entries and paths | A session does not refuse a write to the content | — |
| Saves through the session | The request, its bounds, the answers and their codes, the file written | A slow, full or missing card only when asked for (`--save-delay`, `--fail`). `--fail save_timeout` answers at once and always leaves the save on the card; a console answers after 20 s, and the save may be there or not | A power cut, storage taken out |
| Directory saves | The declaration, which files are taken or left out and why, the size, the restore | One capture, at the end; a console also takes them during play | The same |
| A damaged save | The previous copy is given back, or none, as on a console | — | — |
| Memory, tasks and storage | The entry's size and what it leaves of the launch store | — | The bounds applied: [limits](limits.md) |
| The session's variables | Every name and value that is the game's to read, and the refusal to set one | `PATH`, `XDG_RUNTIME_DIR` and the simulator's own are added; `LANG` is set only with `--language`, and the console's settings for SDL and OpenAL only with `--console-env`, which needs the devices they name. What `--lab-env` sets is no console's, and the record says so | — |
| How a session ends | SIGTERM, 3 s, SIGKILL, for every process of the game (Linux); the game's own status | The 120 s for the first picture are not applied to a game of these profiles: the simulator has no display card to tell it from | The system button, storage taken out while playing |
| The game's own menu | Its rule, the order, `MUN_MENU_ENTRY` | — | How the options look |
| MUN Shape | The console's own checker, and the files byte for byte | — | How it looks and moves |
| The front display, `mun-display/1` | Every message taken or dropped, every answer, the picture's levels, its expiry | `asleep` lasts the whole session, so waking is not simulated; the count of pictures "that can have been shown" is a ceiling: a console shows that many, or a few less | A picture on the panel, its brightness, its care, its sleep |
| Runtime profiles and libraries | `linux-arm64-v0` and `linux-arm64-gl-v0`: the list is MUN OS's | OpenGL is drawn in software | The GPU, its driver, speed |
| Errors | The codes of saves, of the package and of a menu option, as MUN OS spells them | — | Results only its launcher gives: `no_image`, `prepare_failed`, `too_hot`, `card_removed` |

Not supported by v0.1.0-dev.6, and so by no package: a display server and
Vulkan (`linux-arm64-wayland-v0`, the devkit's beta), and telling a game
the console's language (`MUN_LANGUAGE`), which belongs to a later MUN OS.
The simulator runs a game of that beta all the same, and with a MUN OS that
has a compositor of its own it tells the first picture by that MUN OS's
module. With v0.1.0-dev.6 the builds of such a game have no edition: they
share one save and one cache, by the ID, and `--fresh` gives up that save
([more](../README.md#the-simulator)).

## What a console has shown

One game made with the devkit has been played on a console, by a person at
the screen, on 20 December 2026. The board was a Radxa Dragon Q6A. MUN OS
lists the same session in its [notes on that
board](https://github.com/Play-MUN/mun-os/blob/v0.1.0-dev.6/docs/mun-dev.md#what-has-been-checked).

| | |
| --- | --- |
| The system | MUN OS build `20261220T125618Z-3be61b834089`. What changed from it to v0.1.0-dev.6 is documentation and tools for the computer |
| The package | A Godot 3 game, `linux-arm64-gl-v0`, made by `mdk pack` on 16 December with an earlier revision of the devkit and of MUN OS |
| The engine | The MUN build of Godot 3 as it was that day, before it had the front display's client. Its version is the one `engines/godot3/engine.pin` names; MUN OS's notes give the number |
| Seen | The game drew on the television with the console's GPU (OpenGL ES 2.0), its first picture 1.75 s after the first launch. It answered a controller. Its saves were confirmed by the console, and restored after leaving the game, after two power cycles and after *Reset settings*. The system button closed it, with its save kept |
| Not seen | Its frame rate; the system button held while a game loads; many launches in a row; *Reset console*; any game made with the devkit as it is now |

MUN OS's virtual console is not a console: it draws in software and has no
front display. In the one of the public v0.1.0-dev.6, a game in C and one
in Godot 3, as `mdk new` starts them and made with this devkit, were
inspected, played and closed with the system button; each saved, and got
its save back after the machine was powered off. A game with a menu and
directory saves was started from Play and from its option.

What has only been seen on computers is marked as such in the README.

## The front display: what has been tried, and where

The front display is experimental in MUN OS and here. What the devkit's
own checks establish about it, and what only a console can:

| | Tried | Where |
| --- | --- | --- |
| The declaration (`[front_display]`) is judged by MUN OS's rule, packed, and read back from the package | yes | any computer, with MUN OS's own tools |
| The simulated panel takes and drops each message as MUN OS's display service does, and answers alike | yes | the SDK environment (Linux), against the service's own code |
| The C client hands the service and the simulated panel the pictures it was given, with no panel, a busy one, one that goes, one asleep, and a wrong or late answer | yes | the SDK environment, built with the address and undefined-behaviour sanitizers |
| `samples/panel-ramp`, `samples/panel-sonar`, `samples/panel-lock` and `samples/panel-terminal` in sessions with the panel present, absent, busy and asleep; the ramp with it lost, and the lock and the terminal with it lost mid-play | yes | `mdk sim --container` |
| The Godot 4 adapter: the client in the MUN build of the engine, its pictures as the panel takes them, its refusals, a cleared and a closed panel, a busy one, and a game without one | yes | `mdk sim --container`, the MUN build of Godot 4 with its headless display |
| The Godot 3 adapter: the same, and its stand-in with FRT's own build | yes | `mdk sim --container`, the MUN build of Godot 3 and FRT's own, drawing off screen in software |
| The rules of the sonar, the lock and the terminal (`make test`) | yes | any computer |
| The drawing of the sonar, the lock and the terminal on the main screen | by hand only, with a software renderer and a virtual display, and played with no panel in MUN OS's virtual console | not part of the checks |
| A picture from the devkit's clients on a console's panel; its brightness, dimming, pixel shift and sleep; the rate it really shows. MUN OS reports 57 frames from a test game on a console's panel, none dropped; that game was not made with these clients | no | needs a console |
| The display service as the console runs it: its own user, its check of who connects, its restart in the middle of a session | no | needs a console |
| A pad's buttons and stick, and a loss of focus, reaching the scenes; their main screen on a television | no | needs a console |

So a game that passes all of the above speaks the panel's protocol as
MUN OS's code reads it and plays the same without the panel. Whether its
pictures look right on the panel itself is for a console to show.

## Engines

| Engine | State | Package |
| --- | --- | --- |
| C with SDL2, OpenGL and OpenAL | available | yes |
| Godot 3, the build `engines/godot3/engine.pin` names | available; an earlier build of the same version was played on a console (below) | yes |
| Godot 4.7.2 | beta | no |
| A display server and Vulkan 1.3 (`linux-arm64-wayland-v0`) | beta | no |

Godot 4 and Vulkan stay in beta, and no package is made for them, until a
released MUN OS has the runtime profile that gives a game a display server:
what the beta profile promises may change until then. A picture drawn by a
software Vulkan device in the simulator says nothing about a console's GPU.

Godot 3 has drawn, saved and restored on a console, in the build and
with the versions [above](#what-a-console-has-shown). The build
`engine.pin` and `template/build.sh` make today adds the front display's
client and has been seen in the simulator and in MUN OS's virtual console.
The engine opens
`libGLESv2.so.2` when it starts drawing, and SDL opens `libudev.so.1` to
find input devices; neither is in the program's own list of libraries.
The MUN OS revision the devkit is pinned to promises both to a game of
the GL profile (`libgles2` and `libudev1`), and the devkit takes a
profile's packages from the list of the MUN OS it checks against. Against
an earlier revision, such as MUN OS's `dev` at `9666e3292f91`, whose list
and system image have neither, `mdk sim --libraries` names them as not
promised, and a Godot 3 package is not expected to draw there. How fast a
Godot 3 game runs on a console has not been measured.
