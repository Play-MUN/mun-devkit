# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
# The engine module of the MUN build of Godot 3: what a game needs from the
# engine on a console and stock Godot 3 does not have.


def can_build(env, platform):
    return platform in ("frt", "x11", "server")


def configure(env):
    # mun_main.cpp stands before the platform's main(); the linker makes the
    # connection, so the platform's sources are built as they are.
    env.Append(LINKFLAGS=["-Wl,--wrap=main"])
