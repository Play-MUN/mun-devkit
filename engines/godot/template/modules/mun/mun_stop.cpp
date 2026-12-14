// Copyright 2026 Iván Moreno Mendoza
// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception

#include "mun_stop.h"

#include "core/object/callable_mp.h"
#include "core/os/thread.h"
#include "scene/main/scene_tree.h"

#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <unistd.h>

// A signal handler may do almost nothing. This one writes a byte to a pipe;
// a thread that waits on the pipe hands the quit to the main thread through
// the engine's message queue, which is made to be written from any thread.
static int wake[2] = { -1, -1 };
static Thread waiter;
static bool installed = false;

static const char STOP = 's';
static const char LEAVE = 'l';

static void on_signal(int) {
    int saved = errno;
    ssize_t ignored = ::write(wake[1], &STOP, 1);
    (void)ignored;
    errno = saved;
}

static void quit_on_the_main_thread() {
    SceneTree *tree = SceneTree::get_singleton();
    if (tree != nullptr) {
        tree->quit(0);
    }
}

static void wait_for_the_signal(void *) {
    char byte = 0;
    ssize_t got;
    do {
        got = ::read(wake[0], &byte, 1);
    } while (got < 0 && errno == EINTR);
    if (got == 1 && byte == STOP) {
        callable_mp_static(&quit_on_the_main_thread).call_deferred();
    }
}

void mun_stop_install() {
    if (installed || ::pipe2(wake, O_CLOEXEC) != 0) {
        return;
    }
    struct sigaction action = {};
    action.sa_handler = on_signal;
    sigemptyset(&action.sa_mask);
    action.sa_flags = SA_RESTART;
    if (::sigaction(SIGTERM, &action, nullptr) != 0) {
        ::close(wake[0]);
        ::close(wake[1]);
        return;
    }
    waiter.start(wait_for_the_signal, nullptr);
    installed = true;
}

void mun_stop_remove() {
    if (!installed) {
        return;
    }
    ::signal(SIGTERM, SIG_DFL);
    // The waiting thread leaves on this byte if no signal ever came.
    ssize_t ignored = ::write(wake[1], &LEAVE, 1);
    (void)ignored;
    waiter.wait_to_finish();
    ::close(wake[0]);
    ::close(wake[1]);
    installed = false;
}
