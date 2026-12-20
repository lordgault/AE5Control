# SPDX-License-Identifier: GPL-3.0-or-later
import sys


def main():
    args = sys.argv[1:]
    if "--keeper" in args:
        from . import keeper
        return keeper.main()
    if "--informe" in args:
        from .card import Card, Status
        print(Status(Card()).report())
        return 0
    if "--version" in args:
        from . import __version__
        print(__version__)
        return 0
    from .ui.app import main as ui_main
    return ui_main([sys.argv[0]] + [a for a in args if not a.startswith("--")])


if __name__ == "__main__":
    sys.exit(main())
