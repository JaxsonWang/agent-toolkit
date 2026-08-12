#!/usr/bin/env python3
"""Build a deterministic single-Skill ZIP without caches, tests, or source-only files."""

from __future__ import annotations

import argparse
import stat
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FIXED_TIMESTAMP = (2026, 1, 1, 0, 0, 0)


def included_files() -> list[Path]:
    required = [
        ROOT / "SKILL.md",
        ROOT / "agents" / "openai.yaml",
        ROOT / "assets" / "adb-control-companion.apk",
    ]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise SystemExit("Missing required packaged files: " + ", ".join(missing))
    return sorted(
        [
            *required,
            *(
                path
                for path in (ROOT / "scripts").glob("**/*.py")
                if path != Path(__file__).resolve()
            ),
            *(ROOT / "references").glob("**/*.md"),
        ],
        key=lambda path: path.relative_to(ROOT).as_posix(),
    )


def build(output: Path) -> None:
    output = output.expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    with zipfile.ZipFile(
        temporary,
        mode="w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
    ) as archive:
        for path in included_files():
            relative = path.relative_to(ROOT).as_posix()
            info = zipfile.ZipInfo(relative, FIXED_TIMESTAMP)
            mode = 0o755 if path.suffix == ".py" else 0o644
            info.external_attr = (stat.S_IFREG | mode) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes())
    temporary.replace(output)
    print(output)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "dist" / "adb-control-android.zip",
    )
    args = parser.parse_args()
    build(args.output)


if __name__ == "__main__":
    main()
