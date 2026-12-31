from __future__ import annotations

import pytest

from plumbum import cli
from plumbum.cli.switches import CSV, Set


class TestSet:
    def test_csv_no_duplicate_unsplit(self):
        # Regression: the per-item csv loop must `return` and not also validate
        # the whole unsplit string (which produced ['a', 'b', 'a,b']).
        assert CSV("a,b") == ["a", "b"]
        assert CSV("a") == ["a"]

    def test_case_sensitive_match(self):
        s = Set("TCP", "UDP", case_sensitive=True)
        assert s("TCP") == "TCP"
        with pytest.raises(ValueError):
            s("tcp")

    def test_csv_preserves_case(self):
        # Case-insensitive matching must not lower-case values handed to
        # callable validators; CSV is Set(str, csv=True).
        assert CSV("AbC,DeF") == ["AbC", "DeF"]
        assert Set(str, csv=True)("AbC") == ["AbC"]

    def test_all_markers_case_insensitive(self):
        s = Set("MIN", "MAX", int, csv=True, all_markers={"ALL"})
        assert s("all") == ["min", "max"]
        assert s("ALL") == ["min", "max"]

    def test_all_markers_case_sensitive(self):
        s = Set(
            "MIN", "MAX", int, csv=True, case_sensitive=True, all_markers={"ALL"}
        )
        assert s("ALL") == ["MIN", "MAX"]
        with pytest.raises(ValueError):
            s("all")


class TestValidator:
    def test_named(self):
        class Try:
            @cli.positional(x=abs, y=str)
            def main(selfy, x, y):
                pass

        assert Try.main.positional == [abs, str]
        assert Try.main.positional_varargs is None

    def test_position(self):
        class Try:
            @cli.positional(abs, str)
            def main(selfy, x, y):
                pass

        assert Try.main.positional == [abs, str]
        assert Try.main.positional_varargs is None

    def test_mix(self):
        class Try:
            @cli.positional(abs, str, d=bool)
            def main(selfy, x, y, z, d):
                pass

        assert Try.main.positional == [abs, str, None, bool]
        assert Try.main.positional_varargs is None

    def test_var(self):
        class Try:
            @cli.positional(abs, str, int)
            def main(selfy, x, y, *g):
                pass

        assert Try.main.positional == [abs, str]
        assert Try.main.positional_varargs is int

    def test_defaults(self):
        class Try:
            @cli.positional(abs, str)
            def main(selfy, x, y="hello"):
                pass

        assert Try.main.positional == [abs, str]


class TestProg:
    def test_prog(self, capsys):
        class MainValidator(cli.Application):
            @cli.positional(int, int, int)
            def main(self, myint, myint2, *mylist):
                print(repr(myint), myint2, mylist)

        _, rc = MainValidator.run(["prog", "1", "2", "3", "4", "5"], exit=False)
        assert rc == 0
        assert capsys.readouterr()[0].strip() == "1 2 (3, 4, 5)"

    def test_failure(self, capsys):
        class MainValidator(cli.Application):
            @cli.positional(int, int, int)
            def main(self, myint, myint2, *mylist):
                print(myint, myint2, mylist)

        _, rc = MainValidator.run(["prog", "1.2", "2", "3", "4", "5"], exit=False)

        assert rc == 2
        value = capsys.readouterr()[0].strip()
        assert "int" in value
        assert "not" in value
        assert "1.2" in value

    def test_defaults(self, capsys):
        class MainValidator(cli.Application):
            @cli.positional(int, int)
            def main(self, myint, myint2=2):
                print(repr(myint), repr(myint2))

        _, rc = MainValidator.run(["prog", "1"], exit=False)
        assert rc == 0
        assert capsys.readouterr()[0].strip() == "1 2"

        _, rc = MainValidator.run(["prog", "1", "3"], exit=False)
        assert rc == 0
        assert capsys.readouterr()[0].strip() == "1 3"
