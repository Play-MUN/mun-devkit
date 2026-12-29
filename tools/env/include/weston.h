/* Copyright 2026 Iván Moreno Mendoza
 * SPDX-License-Identifier: Apache-2.0
 *
 * The one declaration a module of Weston needs from the program's own header:
 * the function Weston calls when it loads the module. Debian packages the
 * headers of Weston's library (libweston-14-dev) and not this one, which
 * Weston's own build installs. The console's module, which the simulator
 * builds from the MUN OS checkout in use (mdk/presentation.py), is written
 * against that one; this stands in for it in the SDK environment. */
#ifndef MUN_DEVKIT_WESTON_H
#define MUN_DEVKIT_WESTON_H

#include <libweston/libweston.h>

/* Returns 0, or a negative number to have Weston stop. Called once, in the
 * compositor's own thread, with the arguments no option has taken. */
WL_EXPORT int wet_module_init(struct weston_compositor *compositor, int *argc, char *argv[]);

#endif
