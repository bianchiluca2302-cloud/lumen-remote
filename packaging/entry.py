"""Punto di ingresso per PyInstaller (gli import relativi di __main__.py non reggono in un exe)."""

from lumen_remote.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
