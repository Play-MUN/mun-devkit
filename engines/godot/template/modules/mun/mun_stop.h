// Copyright 2026 Iván Moreno Mendoza
// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception

#ifndef MUN_STOP_H
#define MUN_STOP_H

// A console stops a game with SIGTERM and gives it three seconds. Stock
// Godot 4 installs no handler: the process dies by the signal, nothing of
// the game runs and the session ends as a crash. With this installed the
// signal becomes the engine's own quit: the scene tree is asked to quit
// with status 0 on the main thread, nodes get their notifications, and the
// process exits by itself.
//
// install() is called once the scene level of the engine exists and
// remove() before it goes; both from the main thread.
void mun_stop_install();
void mun_stop_remove();

#endif // MUN_STOP_H
