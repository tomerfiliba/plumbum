from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import get_type_hints

import pytest

from plumbum.cli import Application, ExistingFile


class App(Application):
    def main(self, file: ExistingFile):
        print(f"file={file.name}")


class KeywordOnlyApp(Application):
    def main(self, file: ExistingFile, *, verbose: bool = False):
        print(f"file={file.name} verbose={verbose}")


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


def test_default_main_not_type_checked(capsys):
    assert get_type_hints(Application.main) == {}
    _, rc = Application.run(["prog"], exit=False)
    assert rc == 1
    assert "main() not implemented" in capsys.readouterr().out


def test_main_overrides_with_pyright():
    pyright = shutil.which("pyright")
    if pyright is None:
        pytest.skip("Pyright is not installed")
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [pyright, "examples/filecopy.py", "examples/geet.py"],
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
