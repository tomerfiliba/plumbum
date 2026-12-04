from __future__ import annotations

import pytest

from plumbum.typed_env import TypedEnv


class TestTypedEnv:
    def test_env(self):
        class E(TypedEnv):
            terminal = TypedEnv.Str("TERM")
            B = TypedEnv.Bool("BOOL", default=True)
            I = TypedEnv.Int(["INT", "INTEGER"])  # noqa: E741  # noqa: E741
            INTS = TypedEnv.CSV("CS_INTS", type=int)

        raw_env = {"TERM": "xterm", "CS_INTS": "1,2,3,4"}
        e = E(raw_env)

        assert e.terminal == "xterm"
        e.terminal = "foo"
        assert e.terminal == "foo"
        assert raw_env["TERM"] == "foo"
        assert "terminal" not in raw_env

        # check default
        assert e.B is True

        raw_env["BOOL"] = "no"
        assert e.B is False

        raw_env["BOOL"] = "0"
        assert e.B is False

        e.B = True
        assert raw_env["BOOL"] == "yes"

        e.B = False
        assert raw_env["BOOL"] == "no"

        assert e.INTS == [1, 2, 3, 4]
        e.INTS = [1, 2]
        assert e.INTS == [1, 2]
        e.INTS = [1, 2, 3, 4]

        with pytest.raises(KeyError):
            e.I  # noqa: B018

        raw_env["INTEGER"] = "4"
        assert e.I == 4
        assert e["I"] == 4

        e.I = "5"
        assert raw_env["INT"] == "5"
        assert e.I == 5
        assert e["I"] == 5

        assert "{I} {B} {terminal}".format(**e) == "5 False foo"
        assert dict(e) == {"I": 5, "B": False, "terminal": "foo", "INTS": [1, 2, 3, 4]}

        r = TypedEnv(raw_env)
        assert "{INT} {BOOL} {TERM}".format(**r) == "5 no foo"

    def test_mapping_writes_go_through_descriptors(self):
        class E(TypedEnv):
            terminal = TypedEnv.Str("TERM")
            B = TypedEnv.Bool("BOOL", default=True)
            I = TypedEnv.Int(["INT", "INTEGER"])  # noqa: E741
            TERM2 = TypedEnv.Str("TERM2")

        raw_env = {"TERM": "xterm", "INTEGER": "4"}
        e = E(raw_env)

        e["terminal"] = "vt100"
        assert e["terminal"] == "vt100"
        assert raw_env["TERM"] == "vt100"
        assert "terminal" not in raw_env

        e.update(B=False)
        assert e.B is False
        assert raw_env["BOOL"] == "no"
        assert "B" not in raw_env

        # A descriptor whose attribute name matches its variable name
        e["TERM2"] = "ansi"
        assert raw_env["TERM2"] == "ansi"

        del e["B"]
        assert "BOOL" not in raw_env
        assert e.B is True  # back to the default

        # Every fallback name is removed, so the value is really gone
        raw_env["INT"] = "5"
        del e["I"]
        assert "INT" not in raw_env
        assert "INTEGER" not in raw_env
        with pytest.raises(KeyError):
            e.I  # noqa: B018
        with pytest.raises(KeyError):
            del e["I"]

        # Undeclared keys still go straight to the environment
        e["OTHER"] = 3
        assert raw_env["OTHER"] == "3"
        del e["OTHER"]
        assert "OTHER" not in raw_env
