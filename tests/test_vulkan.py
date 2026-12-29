# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""The Vulkan sample (samples/hello-vulkan) in a session with a display
server: the beta profile's path, with no engine in it.

What this establishes, in the SDK environment: the sample builds with the
console's options; the simulator gives it a display server of the session's
own; it is given a device that offers Vulkan 1.3 or later and says which;
it shows an image, whose colours and words are read in the display server's
own screenshot; it leaves with the controller's B, as those words say; its
first picture is told by the module of the MUN OS in use, if that one has it;
it ends cleanly when stopped; and it loads nothing the beta profile's packages
do not bring.

The device here is Mesa's software one. Nothing is said about a console's
GPU, its driver or its speed.

Skipped, with the reason, without the SDK environment."""

import json
import re
import shutil
import subprocess  # nosec B404: runs mdk as a developer would
import sys
import tempfile
import unittest
from pathlib import Path

from godot3 import environment
from pictures import pixel, read_png
from support import MUN_OS, ROOT, isolate_git, kept_in, needs
from test_vulkan_picture import SAYS, read_writing

from mdk import osrepo, presentation

# MUN's accent, #E39A63, and the dark ink of the native sample's background, #16202B: the whole screen, and what is
# written on it.
ACCENT = (0xE3, 0x9A, 0x63)
INK = (0x16, 0x20, 0x2B)

# A player at a controller. Linked into a copy of the sample, whose own source is not touched: the first time the
# sample looks at what happened, SDL is given a controller of its own making (a virtual one, which it treats as any
# other), and some images later that controller's BUTTON is pressed.
PLAYER = """
#include <SDL2/SDL.h>

int __real_SDL_PollEvent(SDL_Event *event);
int __wrap_SDL_PollEvent(SDL_Event *event);

int __wrap_SDL_PollEvent(SDL_Event *event)
{
	static int looks;
	static SDL_Joystick *pad;

	if (looks++ == 0)
		pad = SDL_JoystickOpen(SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER,
			SDL_CONTROLLER_AXIS_MAX, SDL_CONTROLLER_BUTTON_MAX, 0));
	if (looks == 20)
		SDL_Log("player: %s pressed (%d)", "BUTTON", SDL_JoystickSetVirtualButton(pad, BUTTON, SDL_PRESSED));
	return __real_SDL_PollEvent(event);
}
"""


# A stand-in for the console's module: it says at once what that one says when it is so.
MODULE = """
#include <stdio.h>
#include <stdlib.h>
#include <weston.h>

static void tell(const char *folder, const char *name)
{
	char partial[256], path[256];
	FILE *report;

	snprintf(partial, sizeof partial, "%s/.%s", folder, name);
	snprintf(path, sizeof path, "%s/%s", folder, name);
	report = fopen(partial, "w");
	fprintf(report, "{\\"format\\": 1, \\"session\\": \\"%s\\", \\"clock\\": \\"monotonic\\","
		" \\"presented_ns\\": null, \\"error_ns\\": null, \\"published_ns\\": 1,"
		" \\"width\\": 321, \\"height\\": 123}", getenv("MUN_SESSION"));
	fclose(report);
	rename(partial, path);
}

WL_EXPORT int wet_module_init(struct weston_compositor *compositor, int *argc, char *argv[])
{
	(void)compositor, (void)argc, (void)argv;
	tell(getenv("XDG_RUNTIME_DIR"), "ready");
	tell(getenv("XDG_RUNTIME_DIR"), "first_image");
	return 0;
}
"""


def mdk(*arguments, timeout=900):
    return subprocess.run(  # nosec B603: this Python and this repository's mdk, no shell, with arguments the test wrote
        [sys.executable, str(ROOT / "mdk"), *arguments], capture_output=True, text=True, timeout=timeout
    )


@needs(environment())
class VulkanSample(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A copy: the sample's own folder is its user's (its build, its screenshots).
        cls.project = Path(tempfile.mkdtemp(prefix="vulkan-", dir=str(ROOT / ".local"))) / "hello-vulkan"
        cls.addClassCleanup(shutil.rmtree, cls.project.parent, True)
        shutil.copytree(ROOT / "samples" / "hello-vulkan", cls.project, ignore=shutil.ignore_patterns("build"))
        done = mdk("build", "--project", str(cls.project))
        cls.built = done.stdout + done.stderr
        if done.returncode != 0:
            raise AssertionError(cls.built)

    def setUp(self):
        isolate_git(self)

    def session(self, *options):
        done = mdk("sim", "--project", str(self.project), "--container", "--json", "--timeout", "120", *options)
        try:
            return json.loads(done.stdout), done.stderr
        except ValueError:
            self.fail(f"standard output is not one JSON value:\n{done.stdout}\n{done.stderr}")

    def test_it_builds_with_the_console_s_options_against_the_beta_profile(self):
        self.assertIn("check: passed", self.built)
        self.assertIn("branch protection: yes", self.built)
        self.assertIn("W-PROFILE-BETA", self.built)
        self.assertIn("needs libSDL2-2.0.so.0, libvulkan.so.1, libc.so.6", self.built)

    def test_it_is_given_a_device_of_vulkan_1_3_or_later_and_shows_an_image(self):
        record, log = self.session("--stop-when", "ready", "--screenshot", "build/screen.png")
        said = re.search(r"hello-vulkan: device (.+), (.+), Vulkan (\d+)\.(\d+)\.\d+", log)
        self.assertIsNotNone(said, log)
        self.assertGreaterEqual((int(said.group(3)), int(said.group(4))), (1, 3))
        self.assertIn("hello-vulkan: first present requested", log)
        self.assertEqual(
            record["display"],
            {
                "server": "weston, headless",
                "mode": "1920x1080",
                "lost": False,
                "screenshot": {"file": "/work/build/screen.png", "taken": True},
            },
        )
        # The display server's own picture of the screen: the sample's two colours and no other, and its words.
        width, height, rows = read_png(self.project / "build" / "screen.png")
        self.assertEqual((width, height), (1920, 1080))
        screen = [[pixel(rows, x, y) for x in range(width)] for y in range(height)]
        self.assertEqual({seen for row in screen for seen in row}, {ACCENT, INK})
        self.assertEqual(read_writing([bytes(seen == INK for seen in row) for row in screen]), SAYS)
        # And it was stopped as a console stops a game, while it was drawing.
        self.assertEqual((record["result"], record["exit_code"]), ("exited", 0))
        self.assertEqual(
            (record["stop"]["requested"], record["stop"]["reason"], record["stop"]["killed"]), (True, "stop", False)
        )
        self.assertIn("asked to stop", log)

    def test_it_leaves_by_itself_after_the_images_it_was_asked_for_at_another_size(self):
        record, log = self.session("--env", "MUN_HELLO_FRAMES=5", "--display", "1280x720")
        self.assertIn("hello-vulkan: 1280x720,", log)
        self.assertIn("hello-vulkan: exit 0 after 5 images", log)
        self.assertEqual((record["result"], record["stop"]["requested"]), ("exited", False))

    def played(self, button):
        """A session of a copy of the sample with a player who presses `button`."""
        holder = Path(tempfile.mkdtemp(prefix="player-", dir=str(ROOT / ".local")))
        self.addCleanup(shutil.rmtree, holder, True)
        project = holder / "hello-vulkan"
        shutil.copytree(ROOT / "samples" / "hello-vulkan", project, ignore=shutil.ignore_patterns("build"))
        (project / "player.c").write_text(PLAYER.replace("BUTTON,", f"{button},").replace('"BUTTON"', f'"{button}"'))
        description = project / "mun-project.toml"
        text = description.read_text(encoding="utf-8")
        wrapped = "make SDL_LIBS='player.c -Wl,--wrap=SDL_PollEvent -lSDL2' WARNINGS=-std=c11"
        self.assertEqual(text.count('run = "make"'), 1)
        description.write_text(text.replace('run = "make"', f'run = "{wrapped}"'), encoding="utf-8")
        built = mdk("build", "--project", str(project))
        self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        done = mdk(
            "sim",
            "--project",
            str(project),
            "--container",
            "--json",
            "--timeout",
            "120",
            "--env",
            "MUN_HELLO_FRAMES=60",
        )
        self.assertIn(f"player: {button} pressed (0)", done.stderr)
        return json.loads(done.stdout), int(re.findall(r"hello-vulkan: exit 0 after (\d+) images", done.stderr)[0])

    def test_it_leaves_with_the_controller_s_b_and_with_no_other_button(self):
        record, images = self.played("SDL_CONTROLLER_BUTTON_B")
        self.assertEqual((record["result"], record["exit_code"], record["stop"]["requested"]), ("exited", 0, False))
        self.assertLess(images, 60)  # it did not wait for the images it was told to leave after
        for other in ("SDL_CONTROLLER_BUTTON_A", "SDL_CONTROLLER_BUTTON_START"):
            with self.subTest(button=other):
                self.assertEqual(self.played(other)[1], 60)

    def test_stopped_again_and_again_while_drawing_it_ends_cleanly_each_time(self):
        for attempt in range(4):
            with self.subTest(attempt=attempt):
                record, _ = self.session("--stop-when", "ready")
                self.assertEqual(
                    (record["result"], record["exit_code"], record["stop"]["killed"]), ("exited", 0, False)
                )
                self.assertFalse(record["display"]["lost"])

    def test_it_loads_nothing_the_beta_profile_s_packages_do_not_bring(self):
        record, _ = self.session("--env", "MUN_HELLO_FRAMES=3", "--libraries")
        account = record["libraries"]
        self.assertTrue(account["judged"])
        self.assertIn("libvulkan.so.1", account["loaded"])
        self.assertEqual((account["outside_profile"], account["unplaced"]), ([], []))

        # The software driver is told apart: no console promises it, and no console has it.
        driver = {found["package"] for found in account["simulator"]}
        self.assertIn("mesa-vulkan-drivers", driver)

    def test_its_first_picture_is_told_by_the_module_of_the_mun_os_in_use(self):
        record, _ = self.session("--stop-when", "ready")
        told = record["first_image"]
        if not (MUN_OS / presentation.SOURCES).is_dir():  # as the pinned release: it has no such profile either
            self.assertNotIn("linux-arm64-wayland-v0", osrepo.mun_card(MUN_OS).validate.PROFILES)
            self.assertFalse(told["seen"])
            self.assertIn("has no compositor of its own", told["why"])
            return
        self.assertTrue(told["seen"], told)
        self.assertEqual(told["size"], "1920x1080")
        # Presented after the game started and before the record closed; the sample says it is ready after it
        # asked for its first image, so the player's stop finds it on the display or on its way there.
        self.assertGreater(told["game_seconds"], 0)
        self.assertLess(record["stages"]["first_image"], record["stages"]["result"])
        self.assertIn(record["console_reason"], ("closed_by_player", "cancelled"))

    def with_module(self, source, *options):
        """A session with a MUN OS that is a copy of the one in use whose
        compositor module is `source`: a stand-in for the console's, so that
        the way to it is covered whichever MUN OS the tests run against."""
        holder = Path(tempfile.mkdtemp(prefix="module-", dir=str(ROOT / ".local")))
        self.addCleanup(shutil.rmtree, holder, True)
        shutil.copytree(MUN_OS / "tools" / "mun-card", holder / "tools" / "mun-card")
        for name in osrepo.lock()["files_sha256"]:
            (holder / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(MUN_OS / name, holder / name)
        (holder / presentation.SOURCES).mkdir(parents=True)
        (holder / presentation.SOURCES / "stand-in.c").write_text(source, encoding="utf-8")
        return mdk(
            "sim",
            "--project",
            str(self.project),
            "--container",
            "--json",
            "--timeout",
            "120",
            "--mun-os",
            str(holder),
            *options,
        )

    def test_a_module_is_built_from_the_mun_os_in_use_loaded_and_believed(self):
        done = self.with_module(MODULE, "--stop-when", "ready")
        self.assertEqual(done.returncode, 0, done.stderr)
        record = json.loads(done.stdout)
        # What only the stand-in says: a size no display here has, and a time it cannot tell.
        self.assertEqual(record["first_image"], {"seen": True, "watched": True, "size": "321x123"})
        self.assertEqual(record["console_reason"], "closed_by_player")

    def test_a_module_that_does_not_build_is_an_error_and_the_game_is_not_started(self):
        done = self.with_module(MODULE.replace("wet_module_init(struct", "wet_module_init(no_such_type"))
        self.assertEqual((done.returncode, done.stdout), (1, ""))
        self.assertIn("E-SIM-DISPLAY", done.stderr)
        self.assertIn("no_such_type", done.stderr)  # the compiler's own words
        self.assertNotIn("hello-vulkan:", done.stderr)

    def test_the_game_s_cache_is_kept_between_runs_and_no_cache_leaves_none(self):
        _, kept = kept_in(self.project)
        record, _ = self.session("--env", "MUN_HELLO_FRAMES=3")
        self.assertEqual(record["cache"], {"given": True})
        held = sorted(path.relative_to(kept) for path in kept.rglob("*"))
        self.assertTrue(held)  # the driver's own, in the folder a console gives it
        shutil.rmtree(kept)
        record, _ = self.session("--env", "MUN_HELLO_FRAMES=3", "--no-cache")
        self.assertFalse(record["cache"]["given"])
        self.assertFalse(kept.exists())

    def test_another_version_of_it_compiles_a_cache_of_its_own(self):
        settings = self.project / "mun-project.toml"
        first = settings.read_text(encoding="utf-8")
        self.addCleanup(settings.write_text, first, encoding="utf-8")
        record, _ = self.session("--env", "MUN_HELLO_FRAMES=3")
        _, kept = kept_in(self.project)
        held = {path: path.stat().st_mtime_ns for path in kept.rglob("*") if path.is_file()}
        self.assertTrue(held)
        settings.write_text(first.replace('version = "0.1.0"', 'version = "0.1.1"'), encoding="utf-8")
        _, other = kept_in(self.project)
        changed, _ = self.session("--env", "MUN_HELLO_FRAMES=3")
        if "game-wayland" not in osrepo.mun_card(MUN_OS).image.VARIANTS:  # as the pinned release: it makes no package
            self.assertEqual((other, record["edition"]["digest"]), (kept, None))  # of this profile, so tells no edition
            self.assertIn("makes no package for linux-arm64-wayland-v0", record["edition"]["why"])
            return
        self.assertNotEqual(changed["edition"]["digest"], record["edition"]["digest"])
        self.assertTrue([path for path in other.rglob("*") if path.is_file()])
        self.assertEqual({path: path.stat().st_mtime_ns for path in kept.rglob("*") if path.is_file()}, held)

    def test_a_folder_named_as_the_picture_is_refused_before_the_session(self):
        (self.project / "build" / "shots").mkdir(exist_ok=True)
        done = mdk(
            "sim",
            "--project",
            str(self.project),
            "--container",
            "--json",
            "--timeout",
            "120",
            "--stop-when",
            "ready",
            "--screenshot",
            "build/shots",
        )
        self.assertEqual(done.returncode, 1)
        self.assertIn("E-SIM-SCREENSHOT", done.stderr)
        self.assertNotIn("hello-vulkan:", done.stderr)  # the game was never started
        self.assertEqual(list((self.project / "build" / "shots").iterdir()), [])

    def test_its_display_lost_while_it_draws_ends_the_session_and_is_not_a_success(self):
        done = mdk("sim", "--project", str(self.project), "--container", "--json", "--timeout", "120", "--lose-display")
        record = json.loads(done.stdout)
        self.assertTrue(record["display"]["lost"])
        self.assertIn(done.returncode, (3, 4))  # the game's own end without a display is its own; never 0
        self.assertEqual(done.returncode, 3 if record["result"] != "exited" or record["stop"].get("killed") else 4)
        self.assertEqual(record["console_reason"], "display_lost")

    def test_its_display_lost_while_it_loads_leaves_it_no_window_and_is_told_from_its_own_failure(self):
        done = mdk(
            "sim",
            "--project",
            str(self.project),
            "--container",
            "--json",
            "--timeout",
            "120",
            "--lose-display",
            "start",
        )
        record = json.loads(done.stdout)
        self.assertEqual(record["display"]["loss"], {"requested": True, "when": "start", "triggered": True})
        self.assertFalse(record["first_image"]["seen"])
        # main.c ends with a status of its own when it can make no window or no device: the console's reason is another.
        self.assertEqual((record["result"], record["console_reason"], done.returncode), ("failed", "display_lost", 3))
        self.assertFalse(record["stop"]["requested"])  # it ended by itself, in the time a console takes to look

    def test_no_disk_is_made_for_it_yet(self):
        done = mdk("pack", "--project", str(self.project), timeout=300)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("E-PROFILE-BETA", done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
