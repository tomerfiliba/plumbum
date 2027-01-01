import os

import pytest

from plumbum.cli import termsize


@pytest.fixture
def no_tty(monkeypatch):
    monkeypatch.setattr(termsize, "_ioctl_GWINSZ", lambda _fd: None)

    def _raise_oserror():
        raise OSError("no controlling terminal")

    monkeypatch.setattr(os, "ctermid", _raise_oserror)


@pytest.mark.usefixtures("no_tty")
def test_env_fallback_when_winsize_unknown(monkeypatch):
    # A pty that was never sized reports 0x0 from TIOCGWINSZ; the
    # LINES/COLUMNS fallback must still be consulted.
    monkeypatch.setenv("LINES", "40")
    monkeypatch.setenv("COLUMNS", "120")
    assert termsize._get_terminal_size_linux() == (120, 40)


def test_ioctl_zero_winsize_is_unknown():
    pty = pytest.importorskip("pty")
    fcntl = pytest.importorskip("fcntl")
    termios = pytest.importorskip("termios")
    import struct

    master, slave = pty.openpty()
    try:
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 0, 0, 0, 0))
        assert termsize._ioctl_GWINSZ(slave) is None
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
        assert termsize._ioctl_GWINSZ(slave) == (24, 80)
    finally:
        os.close(master)
        os.close(slave)


@pytest.mark.usefixtures("no_tty")
def test_non_positive_env_size_is_unknown(monkeypatch):
    monkeypatch.setenv("LINES", "-5")
    monkeypatch.setenv("COLUMNS", "0")
    assert termsize._get_terminal_size_linux() is None


def test_get_terminal_size_rejects_non_positive(monkeypatch):
    monkeypatch.setattr(termsize.platform, "system", lambda: "Linux")
    monkeypatch.setattr(termsize, "_get_terminal_size_linux", lambda: (0, 0))
    assert termsize.get_terminal_size() == (80, 25)
    assert termsize.get_terminal_size(default=(0, 0)) == (0, 0)
