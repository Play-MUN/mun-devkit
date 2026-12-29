# Copyright 2026 Iván Moreno Mendoza
# SPDX-License-Identifier: Apache-2.0

"""`mdk sim --container` is the same command run in the SDK environment: the
options given are repeated there one by one (mdk/cli.py, _sim_arguments).
Here every option the command has is given at once, repeated, and read by the
same parser again: an option added to the one and not to the other would be
taken on the computer and lost on the way to the session."""

import unittest

from support import SAMPLE

from mdk import cli

# What says where the command runs and on what, which the environment has its own answer to.
OF_THE_CALL = {"--project", "--mun-os", "--container", "--help"}


def sim_options():
    """The options of `mdk sim`, as its parser has them."""
    [commands] = [
        action for action in cli.parser()._actions if getattr(action, "choices", None) and action.dest == "command"
    ]
    return [action for action in commands.choices["sim"]._actions if not OF_THE_CALL & set(action.option_strings)]


class Repeated(unittest.TestCase):
    def given(self):
        """Every option once, or twice where it may be repeated, each with a
        value of its own kind."""
        line = []
        for number, action in enumerate(sim_options(), 1):
            name = action.option_strings[-1]
            if action.nargs == 0:
                line.append(name)
            elif action.choices:
                line += [name, list(action.choices)[-1]]
            elif type(action).__name__ == "_AppendAction":
                line += [name, f"A{number}=one", name, f"B{number}=two words"]
            else:
                line += [name, str(number + 0.5) if action.type is float else f"value-{number}"]
        return line

    def test_every_option_reaches_the_environment_as_it_was_given(self):
        asked = cli.parser().parse_args(["sim", "--project", str(SAMPLE), "--container", *self.given()])
        for action in sim_options():
            self.assertNotEqual(getattr(asked, action.dest), action.default, action.option_strings)
        repeated = cli._sim_arguments(asked)
        self.assertEqual([word for word in repeated if word in OF_THE_CALL], [])
        again = vars(cli.parser().parse_args(["sim", *repeated]))
        for action in sim_options():
            self.assertEqual(again[action.dest], getattr(asked, action.dest), action.option_strings)

    def test_none_given_repeats_what_the_command_has_by_itself(self):
        plain = cli.parser().parse_args(["sim"])
        self.assertEqual(vars(cli.parser().parse_args(["sim", *cli._sim_arguments(plain)])), vars(plain))


if __name__ == "__main__":
    unittest.main()
