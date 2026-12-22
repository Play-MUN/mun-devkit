# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: MIT-0
# MUN Panel Ramp. Built by `mdk build` inside the SDK environment, with the
# options a console program is compiled with. `make test` tries the main
# screen's table on this computer: it needs no screen, no panel and no library.
MUN_DEVKIT ?= ../..
BUILD      ?= build
HOST_BUILD ?= build-host
CC         ?= gcc
CFLAGS     ?= -O2 -g0
WARNINGS    = -std=c11 -Wall -Wextra -Wpedantic -Wshadow -Wconversion -Wno-sign-conversion
CLIENT      = $(MUN_DEVKIT)/client/c
SRC         = src/main.c src/table.c src/draw.c src/screen.c
HEADERS     = src/table.h src/draw.h src/screen.h
SDL_CFLAGS ?= $(shell sdl2-config --cflags)
SDL_LIBS   ?= $(shell sdl2-config --libs)
include $(MUN_DEVKIT)/mk/hardening.mk

$(BUILD)/panel-ramp: $(SRC) $(HEADERS) $(CLIENT)/mun_display.c $(CLIENT)/mun_display.h $(CLIENT)/mun.c $(CLIENT)/mun.h Makefile $(MUN_DEVKIT)/mk/hardening.mk
	mkdir -p $(BUILD)
	$(CC) $(WARNINGS) $(CFLAGS) $(MUN_HARDEN_CFLAGS) -I$(CLIENT) $(SDL_CFLAGS) -o $@ $(SRC) $(CLIENT)/mun_display.c $(CLIENT)/mun.c $(MUN_HARDEN_LDFLAGS) $(SDL_LIBS)

test: src/table.c src/table.h src/draw.c src/draw.h tests/test_table.c
	mkdir -p $(HOST_BUILD)
	$(CC) $(WARNINGS) -Werror -Isrc -o $(HOST_BUILD)/test_table tests/test_table.c src/table.c src/draw.c
	$(HOST_BUILD)/test_table

clean:
	rm -rf $(BUILD) $(HOST_BUILD)

.PHONY: test clean
