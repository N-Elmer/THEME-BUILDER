"""pack: theme packs.

    animated-wallpaper pack list [--json]           installed themes
    animated-wallpaper pack accents                 the ten system accents and which are free
    animated-wallpaper pack new <dir> --id <id> --name "<Name>" [--accent <accent>]   scaffold a pack
    animated-wallpaper pack validate <dir>          check a pack; exit code 0 = installable
    animated-wallpaper pack icons-preview <dir> <out.png>   contact sheet of the pack's icon set
    animated-wallpaper pack render <dir> [--size WxH] [--gpu auto|fast|battery] [--fps N]
                                                    render the pack's wallpaper again with its own renderer,
                                                    for this computer's largest monitor (or the given size)
    animated-wallpaper pack install <dir>           validate, then install (icons, shell theme, colours, video)
    animated-wallpaper pack remove <id>             uninstall a theme
    animated-wallpaper pack update-icons            draw icons for apps installed since the themes were built
    animated-wallpaper pack sync                    regenerate the per-accent app colour files
    animated-wallpaper pack builds [--json]         AI theme builds
    animated-wallpaper pack delete-build <dir>      delete a build folder (refused while its AI session is open)
    animated-wallpaper pack rename-build <dir> "<new name>"   rename a build and the theme installed from it
    animated-wallpaper pack state                   everything the Settings app shows, as JSON

The pack format is specified in assets/builder/THEME_SPEC.default.md.
"""

from __future__ import annotations

import json
import re

from src.model import appcolors, build as builds
from src.model.build import Build, BuildError
from src.model.desktop import DESKTOP
from src.model.pack import Pack
from src.model.theme import ACCENTS, LIBRARY, installing


def _option(args: list[str], name: str, default=None):
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else default


def _build_states() -> list[dict]:
    installed, sessions = LIBRARY.themes(), builds.ai_sessions()
    return [b.state(installed, sessions) for b in Build.all()]


def main(args: list[str]) -> int:
    cmd, rest = (args[0] if args else "help"), args[1:]
    try:
        if cmd == "list":
            themes = LIBRARY.themes()
            if "--json" in rest:
                print(json.dumps([t.public() for t in themes.values()], indent=1))
                return 0
            current = DESKTOP.current()
            if not themes:
                print("no themes installed: build one in the Theme Builder")
            for t in themes.values():
                print(f"{'*' if t.id == current else ' '} {t.id:26s} {t.name:28s} accent {t.accent}")
        elif cmd == "accents":
            owners = LIBRARY.accent_owners()
            for accent, (bg, _fg, _link) in sorted(ACCENTS.items()):
                print(f"  {accent:14s} {bg}  {('used by ' + owners[accent]) if accent in owners else 'free'}")
        elif cmd == "new" and rest and not rest[0].startswith("--"):
            return Pack.new(rest[0], _option(rest, "--id"), _option(rest, "--name"), _option(rest, "--accent"))
        elif cmd == "validate" and rest:
            report, _manifest = Pack(rest[0]).validate()
            report.show()
            return 1 if report.errors else 0
        elif cmd == "render" and rest and not rest[0].startswith("--"):
            size = _option(rest, "--size")
            if size and not re.match(r"^\d{2,5}x\d{2,5}$", size):
                print("--size is WIDTHxHEIGHT, e.g. 1920x1080")
                return 1
            return Pack(rest[0]).render(tuple(int(v) for v in size.split("x")) if size else None,
                                        _option(rest, "--gpu", "auto"), int(_option(rest, "--fps", "20")))
        elif cmd == "icons-preview" and len(rest) == 2:
            return Pack(rest[0]).icons_preview(rest[1])
        elif cmd == "update-icons":
            Pack.update_icons()
        elif cmd == "install" and rest:
            return Pack(rest[0]).install()
        elif cmd == "remove" and rest:
            return Pack.remove(rest[0])
        elif cmd == "sync":
            print("accent files:", ", ".join(appcolors.sync_overlays()))
        elif cmd == "builds":
            states = _build_states()
            if "--json" in rest:
                print(json.dumps(states, indent=1))
            else:
                for b in states:
                    print(f"{b['created']}  {b['state']:10s} {b['name']}  ({b['engine']})"
                          + ("  [AI session open]" if b["session"] else "") + f"  {b['dir']}")
        elif cmd == "delete-build" and rest:
            build = Build(rest[0])
            build.delete()
            print(f"deleted {build.dir}")
        elif cmd == "rename-build" and len(rest) == 2:
            print(Build(rest[0]).rename(rest[1]))
        elif cmd == "state":
            themes = LIBRARY.themes()
            print(json.dumps({"themes": [t.public() for t in themes.values()], "builds": _build_states(),
                              "engines": builds.engines(), "installing": [t for t in themes if installing(t)]}))
        else:
            print(__doc__)
            return 0 if cmd == "help" else 1
    except BuildError as e:
        print(e)
        return 1
    return 0
