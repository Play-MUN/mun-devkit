// Copyright 2026 Iván Moreno Mendoza
// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception

// Where the game's pack is, on a console.
//
// A console starts a game's entry with no arguments, in the session's
// working directory, and the game's pack is in the card's content
// (MUN_CONTENT_DIR). The engine looks for its main pack inside the
// executable, beside it and in the working directory: never there. Started
// with no arguments in a session whose content holds a game.pck, the engine
// is therefore given `--main-pack <content>/game.pck`, its own ordinary way
// of being told. With any argument, or outside such a session, it starts as
// it always does.
//
// The linker puts this function before the platform's main()
// (`-Wl,--wrap=main`, set in config.py), so that no source of the engine or
// of its platform is changed. It runs before anything of the engine exists:
// it uses the C library only and allocates nothing.

#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

extern "C" {
int __real_main(int argc, char **argv);
int __wrap_main(int argc, char **argv);
}

int __wrap_main(int argc, char **argv) {
    // The engine keeps pointers into its arguments for as long as it runs.
    static char pack[4096];
    static char option[] = "--main-pack";
    static char *with_pack[4];

    const char *content = getenv("MUN_CONTENT_DIR");
    if (argc != 1 || content == NULL || content[0] != '/') {
        return __real_main(argc, argv);
    }
    int length = snprintf(pack, sizeof(pack), "%s/game.pck", content);
    if (length < 0 || (size_t)length >= sizeof(pack) || access(pack, R_OK) != 0) {
        fprintf(stderr, "mun: no readable game.pck in the card's content (%s)\n", content);
        return __real_main(argc, argv);
    }
    with_pack[0] = argv[0];
    with_pack[1] = option;
    with_pack[2] = pack;
    with_pack[3] = NULL;
    return __real_main(3, with_pack);
}
