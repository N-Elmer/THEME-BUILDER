"""The wallpaper player: plays a video in a seamless loop on the desktop layer (X11).

    player-service play <video file>     start the player if needed and play this file
    player-service start                 start the player on the file it played last (used at login)
    player-service pause | resume        the pause watcher's freeze / continue
    player-service user-pause | user-resume    your own pause; the watcher never undoes it
    player-service status                playing|paused|user-paused|stopped <file>, then frames shown/skipped
    player-service quit

    options for the first start:  --decoder intel|nvidia|cpu   (default intel: VA-API on the Intel GPU)
                                  --window                      a normal 960x600 window instead of the
                                                                desktop layer (for testing)

One process, one window per monitor.  GStreamer decodes on the GPU and hands the frames to OpenGL
without copying them through memory.  The loop uses a segment seek, so there is no gap or reload at
the loop point.  Use it through model/player.py (PlayerControl), which also remembers the state.
"""

from __future__ import annotations

import os
import sys

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Gst", "1.0")
gi.require_version("GstVideo", "1.0")
gi.require_version("GdkX11", "3.0")
from gi.repository import Gdk, GdkX11, Gio, GLib, Gst, GstVideo, Gtk     # noqa: E402,F401

from src import paths                                                    # noqa: E402
from src.model.player import DECODERS, PLAYER                            # noqa: E402

HARDWARE = {"intel": ("vah264dec", "vah265dec", "vavp9dec", "vaav1dec"),
            "nvidia": ("nvh264dec", "nvh265dec", "nvvp9dec", "nvav1dec")}


def set_ranks(decoder: str) -> None:
    """make decodebin pick the wanted decoder; never wake a GPU that was not asked for"""
    registry = Gst.Registry.get()
    for kind, names in HARDWARE.items():
        for name in names:
            feature = registry.lookup_feature(name)
            if feature:
                feature.set_rank(Gst.Rank.PRIMARY + 100 if kind == decoder else Gst.Rank.NONE)


class Screen:
    """One monitor: a window on the desktop layer and its own pipeline."""

    def __init__(self, app: "Player", monitor, windowed: bool) -> None:
        self.app, self.pipe, self.path, self.sink, self.first = app, None, None, None, True
        self.win = Gtk.ApplicationWindow(application=app, title="Animated wallpaper")
        self.win.set_decorated(windowed)
        self.win.set_app_paintable(True)
        # GStreamer draws straight into the window through EGL: decoded frames stay on the GPU
        # (GTK 3's own OpenGL is GLX on X11, which cannot take them without a copy through memory)
        self.area = Gtk.DrawingArea()
        self.win.add(self.area)
        g = monitor.get_geometry()
        if windowed:
            self.win.set_default_size(960, 600)
        else:
            self.win.set_type_hint(Gdk.WindowTypeHint.DESKTOP)
            self.win.set_accept_focus(False)
            self.win.set_skip_taskbar_hint(True)
            self.win.set_skip_pager_hint(True)
            self.win.set_keep_below(True)
            self.win.stick()
            self.win.move(g.x, g.y)
            self.win.set_default_size(g.width, g.height)
            self.win.set_size_request(g.width, g.height)
        self.win.show_all()
        if not windowed:
            self.win.get_window().lower()
        self.xid = self.area.get_window().get_xid()

    def play(self, path: str) -> None:
        self.stop()
        self.path = path
        pipe = Gst.Pipeline.new()
        src = Gst.ElementFactory.make("filesrc")
        src.set_property("location", path)
        dec = Gst.ElementFactory.make("decodebin")
        self.sink = Gst.ElementFactory.make("glimagesink")   # a fresh sink per file: an element cannot
        self.sink.set_property("force-aspect-ratio", False)  # move between pipelines
        for e in (src, dec, self.sink):
            pipe.add(e)
        src.link(dec)
        head = self.sink                                 # what the decoded picture is linked to
        if self.app.decoder == "intel":
            # keep the VA-API frame on the GPU: hand it to OpenGL as a DMABuf instead of copying it
            post, caps = Gst.ElementFactory.make("vapostproc"), Gst.ElementFactory.make("capsfilter")
            if post and caps:
                caps.set_property("caps", Gst.Caps.from_string("video/x-raw(memory:DMABuf)"))
                pipe.add(post)
                pipe.add(caps)
                post.link(caps)
                caps.link(self.sink)
                head = post

        def pad_added(_dec, pad) -> None:
            caps = pad.get_current_caps() or pad.query_caps(None)
            if caps.to_string().startswith("video/") and not head.get_static_pad("sink").is_linked():
                pad.link(head.get_static_pad("sink"))
            else:                                        # sound (or a second picture) is not played
                fake = Gst.ElementFactory.make("fakesink")
                pipe.add(fake)
                fake.sync_state_with_parent()
                pad.link(fake.get_static_pad("sink"))
        dec.connect("pad-added", pad_added)
        bus = pipe.get_bus()
        bus.add_signal_watch()
        bus.connect("message", self.on_message)
        bus.enable_sync_message_emission()
        bus.connect("sync-message::element", self.on_sync)
        self.pipe, self.first = pipe, True
        pipe.set_state(Gst.State.PAUSED)                 # on_message starts the loop once it is ready

    def on_sync(self, _bus, message) -> None:
        if GstVideo.is_video_overlay_prepare_window_handle_message(message):
            message.src.set_window_handle(self.xid)

    def on_message(self, _bus, m) -> None:
        if m.src is not self.pipe and m.type not in (Gst.MessageType.ERROR, Gst.MessageType.EOS):
            return
        if m.type == Gst.MessageType.ASYNC_DONE and self.first:
            self.first = False                           # play as one endless segment: no EOS at the end
            self.pipe.seek(1.0, Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.SEGMENT,
                           Gst.SeekType.SET, 0, Gst.SeekType.NONE, 0)
            if not self.app.paused:
                self.pipe.set_state(Gst.State.PLAYING)
        elif m.type == Gst.MessageType.SEGMENT_DONE:
            self.pipe.seek(1.0, Gst.Format.TIME, Gst.SeekFlags.SEGMENT, Gst.SeekType.SET, 0, Gst.SeekType.NONE, 0)
        elif m.type == Gst.MessageType.EOS:              # a file that cannot do segments: plain restart
            self.pipe.seek_simple(Gst.Format.TIME, Gst.SeekFlags.FLUSH, 0)
        elif m.type == Gst.MessageType.ERROR:
            err, _debug = m.parse_error()
            print(f"player: {err.message}", file=sys.stderr, flush=True)
            self.app.error = err.message
            self.app.publish()

    def stats(self):
        """the video sink's own count of frames shown and frames skipped for being late"""
        if not self.pipe or not self.sink:
            return None
        it = self.sink.iterate_recurse()
        while True:
            ok, element = it.next()
            if ok != Gst.IteratorResult.OK:
                return None
            if element.find_property("stats"):
                return element.get_property("stats")

    def set_paused(self, paused: bool) -> None:
        if self.pipe and not self.first:
            self.pipe.set_state(Gst.State.PAUSED if paused else Gst.State.PLAYING)

    def stop(self) -> None:
        if self.pipe:
            self.pipe.get_bus().remove_signal_watch()
            self.pipe.set_state(Gst.State.NULL)
            self.pipe = None


class Player(Gtk.Application):
    def __init__(self) -> None:
        super().__init__(application_id=paths.PLAYER_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.screens: list[Screen] = []
        self.path, self.error, self.decoder = None, None, "intel"
        self.watch_paused = self.user_paused = self.windowed = False

    @property
    def paused(self) -> bool:
        return self.watch_paused or self.user_paused

    def publish(self) -> None:
        """what the player is doing, for the watcher and the Settings app (one cheap file read)"""
        try:
            os.makedirs(paths.RUNTIME, exist_ok=True)
            state = "error" if self.error else "user-paused" if self.user_paused else \
                "paused" if self.watch_paused else "playing"
            tmp = paths.PLAYER_STATUS + ".tmp"
            with open(tmp, "w") as fh:
                fh.write(f"{state}\n{self.path or ''}\n{os.getpid()}\n{self.decoder}\n")
            os.replace(tmp, paths.PLAYER_STATUS)
        except OSError:
            pass

    def set_pause(self, who: str, on: bool) -> None:
        if who == "user":
            self.user_paused = on
            if not self.windowed:
                PLAYER.remember(user_paused=on)
        else:
            self.watch_paused = on
        for s in self.screens:
            s.set_paused(self.paused)
        self.publish()

    def do_startup(self) -> None:
        Gtk.Application.do_startup(self)
        # the same commands as actions, so the watcher can send them over D-Bus without starting Python
        for name, who, on in (("pause", "watch", True), ("resume", "watch", False),
                              ("user-pause", "user", True), ("user-resume", "user", False)):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda _a, _p, w=who, o=on: self.screens and self.set_pause(w, o))
            self.add_action(action)

    def do_shutdown(self) -> None:
        try:
            os.remove(paths.PLAYER_STATUS)
        except OSError:
            pass
        Gtk.Application.do_shutdown(self)

    def do_command_line(self, cl) -> int:
        try:
            return self.command(cl)
        except Exception as e:                           # never leave the caller waiting
            cl.printerr_literal(f"player: {e}\n")
            return 1

    def command(self, cl) -> int:
        a = cl.get_arguments()[1:]
        cmd = a[0] if a else "status"
        if cmd == "start":                               # at login: the file played last
            if self.screens:
                return 0
            remembered = PLAYER.state()
            if not remembered.get("video") or not os.path.isfile(remembered["video"]):
                cl.printerr_literal("nothing to start: no video has been played yet\n")
                return 1
            a, cmd = ["play", remembered["video"]] + a[1:], "play"
            self.user_paused = bool(remembered.get("user_paused"))
        if cmd == "play" and len(a) >= 2:
            path = a[1] if os.path.isabs(a[1]) else os.path.join(cl.get_cwd() or "", a[1])
            if not os.path.isfile(path):
                cl.printerr_literal(f"no such file: {path}\n")
                return 1
            if not self.screens:
                self.windowed = "--window" in a
                wanted = a[a.index("--decoder") + 1] if "--decoder" in a and a.index("--decoder") + 1 < len(a) \
                    else PLAYER.state().get("decoder", "intel")
                self.decoder = wanted if wanted in DECODERS else "intel"
                set_ranks(self.decoder)
                display = Gdk.Display.get_default()
                monitors = [display.get_monitor(i) for i in range(display.get_n_monitors())]
                self.screens = [Screen(self, m, self.windowed) for m in (monitors[:1] if self.windowed else monitors)]
                self.hold()
            self.path, self.error = path, None
            if not self.windowed:
                PLAYER.remember(video=path, decoder=self.decoder)
            for s in self.screens:
                s.play(path)
            self.publish()
        elif cmd in ("pause", "resume", "user-pause", "user-resume") and self.screens:
            self.set_pause("user" if cmd.startswith("user-") else "watch", cmd.endswith("pause"))
        elif cmd == "status":
            state = "stopped" if not self.screens else "error" if self.error else \
                "user-paused" if self.user_paused else "paused" if self.watch_paused else "playing"
            cl.print_literal(f"{state} {self.path or ''}\n")
            for s in self.screens:                       # counted since the last loop point
                stats = s.stats()
                if stats:
                    _ok, shown = stats.get_uint64("rendered")
                    _ok, late = stats.get_uint64("dropped")
                    cl.print_literal(f"frames shown {shown}, skipped {late}\n")
        elif cmd == "quit":
            for s in self.screens:
                s.stop()
            self.quit()
        elif not self.screens:
            cl.printerr_literal(__doc__)
            return 1
        return 0


def main(args: list[str]) -> int:
    if not args or args[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    os.environ.setdefault("GST_GL_PLATFORM", "egl")      # EGL takes the decoder's frames without a copy
    os.environ.setdefault("GST_GL_WINDOW", "x11")
    Gst.init(None)
    return Player().run(["animated-wallpaper-player"] + args)
