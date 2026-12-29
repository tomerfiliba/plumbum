from __future__ import annotations

import functools

from plumbum.cli import Application, ExistingFile, autoswitch, positional, switch


def passthrough(func):
    """A decorator that reshapes the signature, as in #755."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        return func(*args, **kwargs)

    return wrapper


class App(Application):
    def main(self, file: ExistingFile):
        print(f"file={file.name}")


class KeywordOnlyApp(Application):
    def main(self, file: ExistingFile, *, verbose: bool = False):
        print(f"file={file.name} verbose={verbose}")


class KeywordArgsApp(Application):
    def main(self, file: ExistingFile, **kwargs: str):
        print(f"file={file.name} kwargs={kwargs}")


class DecoratedApp(Application):
    @passthrough
    def main(self, file: ExistingFile):
        print(f"file={file.name}")


def test_access_annotations(capsys):
    _, rc = App.run(["prog", "pyproject.toml"], exit=False)
    assert rc == 0
    stdout, _ = capsys.readouterr()
    assert "file=pyproject.toml" in stdout


def test_annotated_keyword_only_argument(capsys):
    _, rc = KeywordOnlyApp.run(["prog", "pyproject.toml"], exit=False)
    assert rc == 0
    stdout, _ = capsys.readouterr()
    assert "file=pyproject.toml verbose=False" in stdout


def test_annotated_var_keyword_argument(capsys):
    _, rc = KeywordArgsApp.run(["prog", "pyproject.toml"], exit=False)
    assert rc == 0
    stdout, _ = capsys.readouterr()
    assert "file=pyproject.toml kwargs={}" in stdout


def test_decorated_main_validates(capsys):
    _, rc = DecoratedApp.run(["prog", "pyproject.toml"], exit=False)
    assert rc == 0
    stdout, _ = capsys.readouterr()
    assert "file=pyproject.toml" in stdout

    _, rc = DecoratedApp.run(["prog", "no-such-file.txt"], exit=False)
    assert rc == 2
    stdout, _ = capsys.readouterr()
    assert "no-such-file.txt" in stdout


def test_decorated_main_arity(capsys):
    _, rc = DecoratedApp.run(["prog", "pyproject.toml", "extra"], exit=False)
    assert rc == 2
    stdout, _ = capsys.readouterr()
    assert "Expected at most 1 positional argument" in stdout


def test_decorated_main_usage(capsys):
    _, rc = DecoratedApp.run(["prog", "--help"], exit=False)
    assert rc == 0
    stdout, _ = capsys.readouterr()
    assert "prog [SWITCHES] file" in stdout


class DecoratedSwitchAndPositionalApp(Application):
    count: int = 0
    limit: int = 0
    value: int = 0

    @switch(["-c", "--count"], int)
    @passthrough
    def set_count(self, count):
        self.count = count

    @autoswitch(int)
    @passthrough
    def set_limit(self, limit):
        self.limit = limit

    @positional(value=int)
    @passthrough
    def main(self, value):
        self.value = value


class DecoratedPositionalArgApp(Application):
    value: int = 0

    @positional(int)
    @passthrough
    def main(self, value):
        self.value = value


def test_decorated_switch_infers_argname(capsys):
    assert DecoratedSwitchAndPositionalApp.set_count._switch_info.argname == "count"  # type: ignore[attr-defined]
    assert DecoratedSwitchAndPositionalApp.set_limit._switch_info.argname == "limit"  # type: ignore[attr-defined]
    _, rc = DecoratedSwitchAndPositionalApp.run(["prog", "--help"], exit=False)
    assert rc == 0
    stdout, _ = capsys.readouterr()
    assert "-c, --count COUNT:int" in stdout
    assert "--set-limit LIMIT:int" in stdout


def test_decorated_positional_kwargs_validates():
    app, rc = DecoratedSwitchAndPositionalApp.run(
        ["prog", "--count", "3", "--set-limit", "5", "42"], exit=False
    )
    assert rc == 0
    assert app.count == 3
    assert app.limit == 5
    assert app.value == 42


def test_decorated_positional_args_validates(capsys):
    app, rc = DecoratedPositionalArgApp.run(["prog", "7"], exit=False)
    assert rc == 0
    assert app.value == 7

    _, rc = DecoratedPositionalArgApp.run(["prog", "not_an_int"], exit=False)
    assert rc == 2
    stdout, _ = capsys.readouterr()
    assert "not_an_int" in stdout
