"""Warn when a pull request looks bigger than one or two features. It never fails the build.

Think of a building inspector counting how many separate jobs a permit covers. A feature normally touches a few "units":
a backend package, a desk feature folder, a desk route. Tests, docs and migrations ride along and are not counted.
Usage: python scripts/pr_size_check.py origin/main
"""

import re
import subprocess
import sys

MAX_UNITS = 6
MAX_FILES = 40
_UNIT = (
    re.compile(r"^(packages/[^/]+)/"),
    re.compile(r"^(apps/(?:api|worker|voice[^/]*))/"),
    re.compile(r"^(apps/admin-web/features/[^/]+)/"),
    re.compile(r"^(apps/admin-web/app/\([^)]+\)/[^/]+)/"),
)
_RIDE_ALONG = re.compile(r"^(tests/|docs/|alembic/|README\.md|AGENTS\.md|.*package-lock\.json|.*/__tests__/|.*\.test\.tsx?$)")


def units(paths: list[str]) -> set[str]:
    found: set[str] = set()
    for path in paths:
        for pattern in _UNIT:
            match = pattern.match(path)
            if match:
                found.add(match.group(1))
                break
    return found


def counted_files(paths: list[str]) -> int:
    return sum(1 for path in paths if not _RIDE_ALONG.match(path))


def message(paths: list[str]) -> str:
    """Empty when the change looks like one or two features. Otherwise a plain warning."""
    parts, files = units(paths), counted_files(paths)
    if len(parts) <= MAX_UNITS and files <= MAX_FILES:
        return ""
    return (
        f"This PR touches {len(parts)} feature areas and {files} source files (guide: at most {MAX_UNITS} areas and {MAX_FILES} files, "
        "about one or two features). Consider splitting it. See docs/skills/pr-size.md. This is a warning, not a failure."
    )


def main(base: str) -> int:
    out = subprocess.run(["git", "diff", "--name-only", f"{base}...HEAD"], capture_output=True, text=True, check=True).stdout
    text = message([line for line in out.splitlines() if line])
    if text:
        print(f"::warning title=Large pull request::{text}")
    else:
        print("PR size looks fine: one or two features.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "origin/main"))
