"""
This module imitates a real module, providing standard syntax
like from `plumbum.colors` and from `plumbum.colors.bg` to work alongside
all the standard syntax for colors.
"""

from __future__ import annotations

import sys

from plumbum.colorlib import ansicolors, main

# Type checkers read this module, not the object placed in sys.modules.
ensure_colors_reset = ansicolors.ensure_colors_reset

# Keep module-like metadata on the proxy object for tools that introspect it.
ansicolors.__name__ = __name__  # type: ignore[attr-defined]
ansicolors.__all__ = [name for name in dir(ansicolors) if not name.startswith("_")]  # type: ignore[attr-defined]
__all__ = ansicolors.__all__


def __dir__() -> list[str]:
    return list(ansicolors.__all__)  # type: ignore[no-any-return, call-overload]


ansicolors.__dir__ = __dir__  # type: ignore[method-assign]

sys.modules[__name__ + ".fg"] = ansicolors.fg  # type: ignore[assignment]
sys.modules[__name__ + ".bg"] = ansicolors.bg  # type: ignore[assignment]
sys.modules[__name__] = ansicolors  # type: ignore[assignment]


if __name__ == "__main__":
    main()
