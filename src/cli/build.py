"""build: AI theme builds.

    animated-wallpaper build --name "<Name>" --image <picture> --prompt-file <file> --engine claude|codex
                             [--flags "<extra cli flags>"]
    animated-wallpaper build --resume <build folder> [--engine claude|codex] [--flags "..."]
                             [--problems-file <file>]     continue a build, or fix what validation (and the
                                                          findings in the file) reports
    animated-wallpaper build --edit <build folder> --request-file <file> [--engine claude|codex] [--flags "..."]
                                                          change a finished theme as the file describes
    animated-wallpaper build --engines                    the installed AI CLIs, one per line
    animated-wallpaper build --models claude|codex        the models offered for an engine, one per line
                                                          (id, then its effort levels)

    --model <model> --effort <level>   the model and effort level of the AI session; an empty value
                                       means the CLI's own setting.  Left out: --resume and --edit use
                                       what the build was made with, a new build the CLI's own setting
    add --dry-run to prepare the workspace without opening the AI session

Opens a terminal running the chosen AI CLI in the build's folder.  Prints that folder.
"""

from __future__ import annotations

from src import paths
from src.files import read_text
from src.model import assistant, build as builds
from src.model.build import Build, BuildError


def _option(args: list[str], name: str, default=None):
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else default


def main(args: list[str]) -> int:
    dry = "--dry-run" in args
    try:
        model, effort = _option(args, "--model"), _option(args, "--effort")
        if "--engines" in args:
            print("\n".join(builds.engines()))
        elif "--models" in args:
            for m in assistant.models(_option(args, "--models", "")):
                print(f"{m['id']:24s} {' '.join(m['efforts'])}")
        elif "--edit" in args:
            if not _option(args, "--request-file"):
                print("--edit needs --request-file <file> describing the change")
                return 1
            build = Build(_option(args, "--edit", ""))
            build.edit(read_text(_option(args, "--request-file")), _option(args, "--engine"),
                       _option(args, "--flags"), dry, model, effort)
            print(build.dir)
        elif "--resume" in args:
            findings = ""
            if _option(args, "--problems-file"):
                findings = read_text(_option(args, "--problems-file"))
            build = Build(_option(args, "--resume", ""))
            build.resume(_option(args, "--engine"), _option(args, "--flags"), findings, dry, model, effort)
            print(build.dir)
        elif all(_option(args, o) for o in ("--name", "--image", "--prompt-file", "--engine")):
            paths.ensure_data_dirs()
            build = Build.create(_option(args, "--name"), _option(args, "--image"),
                                 read_text(_option(args, "--prompt-file")), _option(args, "--engine"),
                                 _option(args, "--flags", ""), dry, model or "", effort or "")
            print(build.dir)
        else:
            print(__doc__)
            return 0 if args[:1] == ["help"] else 1
    except (BuildError, OSError) as e:
        print(e)
        return 1
    return 0
