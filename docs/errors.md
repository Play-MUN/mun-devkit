# What `mdk` says when something is wrong

Every problem `mdk` reports has a code, a sentence that says what happened
and, where there is one, what to do about it. An `E-` code stops the step; a
`W-` code is a remark and the step goes on. This page lists them all: a test
fails if `mdk` can say a code that is not here.

`mdk check --json` gives the same reports as data, with the code in `code`.

## Your computer and the tools

| Code | When |
| --- | --- |
| `E-ENV-DOCKER` | No container runtime was found. Install one that runs `linux/arm64` containers |
| `E-ENV-RUNTIME` | A container runtime is installed and not running. Start it |
| `E-ENV` | The SDK build environment has not been built here yet: `mdk env build` |
| `E-ENV-BUILD` | Building that environment failed; the reason is printed above the report |
| `E-OS-TOOLS` | No MUN OS checkout was found: `mdk os fetch` |
| `E-OS-FETCH` | Git failed while fetching MUN OS |
| `E-OS-PIN` | With `MDK_STRICT_PIN=1`: the MUN OS found is not the very commit the lock names, whether its tools differ or only the commit does. Also after a fetch that did not bring what the lock describes |
| `E-TOOL` | A tool `mdk` runs (Git, the container runtime) ended with an error it did not expect; its own message follows |
| `E-OS-REFERENCE` | A development reference of MUN OS was asked for (`MDK_OS_REFERENCE=development`) and there is none here, or it could not be made from the checkout named |
| `E-HOST-ARCH` | The game cannot run on this computer: it is an AArch64 Linux program. Use `mdk sim --container` |

## The project

| Code | When |
| --- | --- |
| `E-PROJECT` | `mun-project.toml` is missing, or has a key or a value `mdk` does not understand |
| `E-PROFILE` | The runtime profile named is not one `mdk` or this MUN OS knows |
| `W-PROFILE-BETA` | The profile named is a beta: MUN OS has proposed it and not accepted it. What it promises may change, and no disk can be made for it yet |
| `E-CARD-ID`, `E-CARD-TITLE`, `E-CARD-VERSION` | The identifier, title or version is not one a console accepts |
| `E-NEW-NAME`, `E-NEW-EXISTS` | `mdk new`: the name cannot be a project's, or the folder is not empty |
| `E-NEW-TEMPLATE` | `mdk new`: the sample it copies has changed in a way the tool did not expect. A defect of the devkit: please report it |
| `E-ARGUMENT` | An option of `mdk sim` has a value it cannot use |
| `E-FAULT` | `mdk sim --fail` names a save fault that does not exist |

## The build

| Code | When |
| --- | --- |
| `E-BUILD` | The project's own build command failed |
| `E-ENTRY` | The entry named in `mun-project.toml` does not exist: build first |
| `E-NOT-ELF`, `E-NOT-PROGRAM` | The entry is not a program a console can start |
| `E-ARCH` | The entry is not a 64-bit AArch64 Linux program |
| `E-SIZE` | The entry is larger than a console copies into memory |
| `E-INTERP`, `E-GLIBC` | The entry was built with another toolchain than the SDK environment's |
| `E-LIB` | The entry is linked against a library the profile does not provide |
| `W-RUNPATH` | The entry has a library search path; nothing will be beside it on a console |
| `E-HARDEN`, `W-HARDEN` | The entry lacks a hardening property: an error with `hardening = "required"`, a remark otherwise |
| `E-HARDEN-BUILD` | A compile command lacks one of the devkit's options |
| `W-HARDEN-BUILD` | `mdk` did not see the compile commands, so it cannot vouch for the option that leaves no mark in a program |

## The content and the disk

| Code | When |
| --- | --- |
| `E-CONTENT` | The content folder does not exist, or the profile has no content |
| `E-CONTENT-LINK` | The content holds a symbolic link; a disk holds files and folders only |
| `E-CONTENT-ENTRY` | The content already has a file with the entry's name |
| `W-CODE` | The content holds program code; a console never runs or loads anything from there |
| `W-CARD-SIZE` | The entry and content nearly fill the disk's size |
| `E-PROFILE-BETA` | `mdk pack`: the project's profile is a beta, and no released MUN OS can read a disk made for it |
| `E-CHECK` | `mdk pack` did not make the disk because the checks do not pass |
| `E-CARD-TOOL` | MUN OS's own tool refused to make the disk; its reason is printed |
| `E-CARD-INVALID` | The disk was made and a console would refuse it. A defect of the devkit: please report it |

## A session in the simulator

| Code | When |
| --- | --- |
| `E-SIM-DISPLAY` | The game's profile gives it a display server, and the simulator could not start its own: there is none on this computer (use `--container`), or it did not come up. Also `--lose-display` with a profile that has no display server |
| `E-SIM-DISPLAY-LOST` | The session's display server was lost while the game ran. The session is ended, and `mdk sim` ends with status 4 even if the game then exits with 0 |
| `E-SIM-NOT-DONE` | `--lose-display` was asked for and the game did not get to say it was ready (it ended first, or its display was lost by itself first): the loss was never tried. The game's own result is kept, and `mdk sim` ends with status 4, or with 3 if the game failed |
| `E-SIM-SCREENSHOT` | `--screenshot` cannot be met: it names a folder or a file in something that is not one, the profile has no display server, or the picture was not taken (the game ended before it said it was ready, the tool failed or did not answer). The file named is left as it was, and `mdk sim` ends with status 4 |
| `E-START` | The game could not be started |
| `W-LIB-UNPLACED` | With `mdk sim --libraries`: the game loaded a library that no package of the SDK environment owns (one of the game's own, or one from a path of its own). `mdk` cannot say whether a console has it |
| `W-LIB-LOADED` | With `mdk sim --libraries`: while it ran, the game loaded a library the profile does not promise. It was found only because the SDK environment has more in it than a console |

## How `mdk sim` ends

| Status | Meaning |
| --- | --- |
| 0 | The game exited with 0, by itself or when it was stopped, and the simulator's own parts held |
| 3 | The game failed, crashed, or had to be killed after the grace period |
| 4 | The game's own result is good and the session is still not one to trust: its display server was lost, or a picture asked for with `--screenshot` was not taken |
| 1 | The session could not be run: one of the errors above |

`mdk sim --json` gives each of these apart: `result` and `exit_code` or
`signal` are the game's; `stop` says whether and why it was stopped;
`display` says whether the display server was lost and, for a picture
asked for, whether it was taken and why not.
