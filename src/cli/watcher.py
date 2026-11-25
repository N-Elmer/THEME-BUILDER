"""watcher: the pause watcher (it also starts the wallpaper at login).

    animated-wallpaper watcher start | stop | restart | status
    animated-wallpaper watcher decide      print the decision for the windows on screen right now
"""

from __future__ import annotations

import os
import signal
import subprocess
import time

from src import paths
from src.service import watcher as service


def _start() -> None:
    if service.running_pid():
        return
    os.makedirs(paths.LOGS, exist_ok=True)
    with open(os.path.join(paths.LOGS, "watcher.log"), "a") as log:
        subprocess.Popen(paths.command("watcher-service"), stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                         start_new_session=True)


def _stop() -> None:
    pid = service.running_pid()
    if pid:
        os.kill(pid, signal.SIGTERM)
        for _ in range(20):
            if not service.running_pid():
                break
            time.sleep(0.1)


def main(args: list[str]) -> int:
    cmd = args[0] if args else "status"
    if cmd == "start":
        _start()
    elif cmd == "stop":
        _stop()
    elif cmd == "restart":
        _stop()
        _start()
    elif cmd == "status":
        print("running" if service.running_pid() else "stopped")
    elif cmd == "decide":
        return service.main(["--once"])
    else:
        print(__doc__)
        return 0 if cmd == "help" else 1
    return 0
