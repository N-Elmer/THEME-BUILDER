"""build: AI theme builds.

    animated-wallpaper build --name "<Name>" --image <picture> --prompt-file <file> --engine claude|codex
                             [--flags "<extra cli flags>"]
    animated-wallpaper build --resume <build folder> [--engine claude|codex] [--flags "..."]
                             [--problems-file <file>]     continue a build, or fix what validation (and the
                                                          findings in the file) reports
    animated-wallpaper build --engines                    the installed AI CLIs, one per line
    add --dry-run to prepare the workspace without opening the AI session

Opens a terminal running the chosen AI CLI in the build's folder.  Prints that folder.
"""

from __future__ import annotations

from src import paths
from src.model import build as builds
from src.model.build import Build, BuildError


def _option(args: list[str], name: str, default=None):
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else default


def main(args: list[str]) -> int:
    dry = "--dry-run" in args
    try:
        if "--engines" in args:
            print("\n".join(builds.engines()))
        elif "--resume" in args:
            findings = ""
            if _option(args, "--problems-file"):
                findings = open(_option(args, "--problems-file")).read()
            build = Build(_option(args, "--resume", ""))
            build.resume(_option(args, "--engine"), _option(args, "--flags"), findings, dry)
            print(build.dir)
        elif all(_option(args, o) for o in ("--name", "--image", "--prompt-file", "--engine")):
            paths.ensure_data_dirs()
            build = Build.create(_option(args, "--name"), _option(args, "--image"),
                                 open(_option(args, "--prompt-file")).read(), _option(args, "--engine"),
                                 _option(args, "--flags", ""), dry)
            print(build.dir)
        else:
            print(__doc__)
            return 0 if args[:1] == ["help"] else 1
    except (BuildError, OSError) as e:
        print(e)
        return 1
    return 0
