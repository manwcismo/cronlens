"""Allow ``python -m cronlens``."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
