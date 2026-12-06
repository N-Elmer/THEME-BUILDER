"""The wallpaper player: plays a video in a seamless loop on the desktop layer (X11).

    player-service play <video file>     start the player if needed and play this file
    player-service start                 start the player on the file it played last (used at login)
    player-service pause | resume        the pause watcher's freeze / continue, on every monitor
    player-service cover <n,n,...>       the pause watcher's freeze on these monitors only ("" = none)
    player-service user-pause | user-resume    your own pause; the watcher never undoes it
    player-service status                playing|paused|user-paused|stopped <file>, then frames shown/skipped
    player-service quit

    options for the first start:  --decoder auto|vaapi|nvidia|cpu   (default auto: the graphics card
                                                                     that uses the least power)
                                  --window                      a normal 960x600 window instead of the
                                                                desktop layer (for testing)

One process, one window per monitor, each with its own pipeline, so each monitor can pause on its own
(a maximised window covers one monitor, not all of them).  Monitors that are plugged in or removed
while it runs get their window added or taken away.  The video fills each monitor: when its shape
differs from the monitor's, it is enlarged until it covers the monitor and the overflow is cut off
evenly (never stretched).

Decoding stays on the graphics card and the frames go to OpenGL without being copied through memory:
VA-API (Intel, AMD) hands them over as DMABufs, NVDEC (NVIDIA) as OpenGL textures.  The loop uses a
segment seek, so there is no gap or reload at the loop point.  Use it through model/player.py
(PlayerControl), which also remembers the state.
"""

from __future__ import annotations

import os
import re
import sys

# In a Wayland session the player runs through Xwayland: a desktop-type window stays at the bottom
# there too, and the zero-copy path (VA-API or NVDEC to EGL) is the same.  GNOME Shell's awt-session
# extension tells the pause watcher which windows cover it.  (Set before GTK is imported: importing
# GTK 3 opens the display.)
if os.environ.get("WAYLAND_DISPLAY") and os.environ.get("DISPLAY"):
    os.environ["GDK_BACKEND"] = "x11"

import gi                                                                # noqa: E402
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Gst", "1.0")
gi.require_version("GstVideo", "1.0")
gi.require_version("GdkX11", "3.0")
from gi.repository import Gdk, GdkX11, Gio, GLib, Gst, GstVideo, Gtk     # noqa: E402,F401

from src import paths                                                    # noqa: E402
from src.files import write_text                                         # noqa: E402
from src.model import gpu                                                # noqa: E402
from src.model.player import PLAYER, decoder_name                        # noqa: E402

CODECS = ("h264", "h265", "vp9", "av1")
VA_DECODER = re.compile(r"^va(renderd\d+)?(h264|h265|vp9|av1)dec$")
NV_DECODER = re.compile(r"^nv(h264|h265|vp9|av1)(sl)?dec$")


def va_device(factory_name: str) -> str | None:
    """the render node a VA-API element works on (its device-path property)"""
    element = Gst.ElementFactory.make(factory_name)
    if element is None:
        return None
    try:
        return element.get_property("device-path")
    except TypeError:
        return None


def choose_decoder(wanted: str) -> tuple[str, str | None]:
    """(decoder, VA render node) the player really uses: the wanted one when this computer has it,
    else the next best.  auto: VA-API on an Intel or AMD card, else NVDEC, else software.
    Never picks a VA-API element that runs on an NVIDIA card (through a translation driver)."""
    registry = Gst.Registry.get()
    names = [f.get_name() for f in registry.get_feature_list(Gst.ElementFactory)]
    vendors = {g["node"]: g["vendor"] for g in gpu.gpus()}
    va = None
    for name in sorted(n for n in names if VA_DECODER.match(n) and n.endswith("h264dec")):
        node = va_device(name)
        if node and vendors.get(node) in ("intel", "amd"):
            va = node
            break
    nv = "nvh264dec" in names and "nvidia" in vendors.values()
    wanted = decoder_name(wanted)
    if wanted == "vaapi" and va:
        return "vaapi", va
    if wanted == "nvidia" and nv:
        return "nvidia", None
    if wanted == "cpu":
        return "cpu", None
    if va:
        return "vaapi", va
    if nv:
        return "nvidia", None
    return "cpu", None


def set_ranks(decoder: str, va_node: str | None) -> None:
    """make decodebin pick the chosen decoder; never wake a graphics card that was not asked for"""
    registry = Gst.Registry.get()
    for factory in registry.get_feature_list(Gst.ElementFactory):
        name = factory.get_name()
        if VA_DECODER.match(name):
            wanted = decoder == "vaapi" and va_device(name) == va_node
        elif NV_DECODER.match(name):
            wanted = decoder == "nvidia"
        else:
            continue
        factory.set_rank(Gst.Rank.PRIMARY + 100 if wanted else Gst.Rank.NONE)


def va_postproc(va_node: str | None) -> str | None:
    """the VA-API post-processing element of the same card as the decoder"""
    registry = Gst.Registry.get()
    for factory in registry.get_feature_list(Gst.ElementFactory):
        name = factory.get_name()
        if re.match(r"^va(renderd\d+)?postproc$", name) and va_device(name) == va_node:
            return name
    return None


def cover(video_w: int, video_h: int, area_w: int, area_h: int) -> tuple[float, float]:
    """(scale x, scale y) that make a video stretched over the whole area show at its own shape: the
    longer side is enlarged and its overflow falls outside the picture, cut off evenly on both sides.
    (1, 1) when the shapes match."""
    if video_w <= 0 or video_h <= 0 or area_w <= 0 or area_h <= 0:
        return 1.0, 1.0
    video, area = video_w / video_h, area_w / area_h
    if abs(video - area) < 0.005:
        return 1.0, 1.0
    return (video / area, 1.0) if video > area else (1.0, area / video)


class Screen:
    """One monitor: a window on the desktop layer and its own pipeline."""

    def __init__(self, app: "Player", index: int, monitor, windowed: bool) -> None:
        self.app, self.index = app, index
        self.pipe = self.path = self.sink = self.overlay = self.shape = None
        self.first, self.video_size = True, None
        self.win = Gtk.ApplicationWindow(application=app, title="Animated wallpaper")
        self.win.set_decorated(windowed)
        self.win.set_app_paintable(True)
        # GStreamer draws straight into the window through EGL: decoded frames stay on the GPU
        # (GTK 3's own OpenGL is GLX on X11, which cannot take them without a copy through memory)
        self.area = Gtk.DrawingArea()
        self.area.connect("size-allocate", lambda *_: self.fit())
        self.win.add(self.area)
        g = monitor.get_geometry()
        self.scale = monitor.get_scale_factor()
        self.geometry = (g.x * self.scale, g.y * self.scale, g.width * self.scale, g.height * self.scale)
        if windowed:
            self.win.set_default_size(960, 600)
        else:
            self.win.set_type_hint(Gdk.WindowTypeHint.DESKTOP)
            self.win.set_accept_focus(False)
            self.win.set_skip_taskbar_hint(True)
            self.win.set_skip_pager_hint(True)
            # no "keep below": that puts a desktop window in the stack's bottom layer, above the desktop
            # layer where the desktop icons' window is (GNOME 50), and the wallpaper would hide the icons
            self.win.stick()
            self.win.move(g.x, g.y)
            self.win.set_default_size(g.width, g.height)
            self.win.set_size_request(g.width, g.height)
        self.win.show_all()
        if not windowed:
            self.win.get_window().lower()
            # click-through: the pointer goes to whatever is under the wallpaper.  The desktop icons' window
            # (GNOME's Desktop Icons NG) moves itself to the bottom whenever it is raised, under the
            # wallpaper for a moment; without this the pointer would leave the icons then, and hovering
            # an icon would flicker between its highlight and its tooltip
            try:
                import cairo
                self.win.input_shape_combine_region(cairo.Region())
            except (ImportError, TypeError):
                pass
        self.xid = self.area.get_window().get_xid()

    @property
    def paused(self) -> bool:
        return self.app.user_paused or self.app.watch_all or self.index in self.app.covered

    def play(self, path: str) -> None:
        self.stop()
        self.path = path
        pipe = Gst.Pipeline.new()
        src = Gst.ElementFactory.make("filesrc")
        src.set_property("location", path)
        dec = Gst.ElementFactory.make("decodebin")
        self.sink = Gst.ElementFactory.make("glimagesink")   # a fresh sink per file: an element cannot
        self.sink.set_property("force-aspect-ratio", False)  # move between pipelines
        # the picture is stretched over the window; shape (an OpenGL pass, see fit) first enlarges it along
        # its longer side so that the stretch gives it back its own shape, with the overflow cut off.
        # When the shapes match it passes the frames on untouched and costs nothing.
        chain = [Gst.ElementFactory.make(n) for n in ("glupload", "glcolorconvert", "gltransformation")]
        self.shape = chain[-1]
        self.shape.set_property("ortho", True)
        if self.app.decoder == "vaapi":
            # keep the VA-API frame on the GPU: hand it to OpenGL as a DMABuf instead of copying it
            name = va_postproc(self.app.va_node)
            post = Gst.ElementFactory.make(name) if name else None
            caps = Gst.ElementFactory.make("capsfilter")
            if post and caps:
                caps.set_property("caps", Gst.Caps.from_string("video/x-raw(memory:DMABuf)"))
                chain = [post, caps] + chain
        # NVDEC needs nothing more: it gives OpenGL textures (memory:GLMemory) that glupload passes on
        chain.append(self.sink)
        for e in [src, dec] + chain:
            pipe.add(e)
        src.link(dec)
        for a, b in zip(chain, chain[1:]):
            a.link(b)
        head = chain[0]                                  # what the decoded picture is linked to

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
        self.pipe, self.first, self.video_size = pipe, True, None
        pipe.set_state(Gst.State.PAUSED)                 # on_message starts the loop once it is ready

    def on_sync(self, _bus, message) -> None:
        if GstVideo.is_video_overlay_prepare_window_handle_message(message):
            self.overlay = message.src
            self.overlay.set_window_handle(self.xid)

    def fit(self) -> None:
        """show the video over the whole window at its own shape (cover, never stretch)"""
        if not self.shape or not self.video_size:
            return
        sx, sy = cover(*self.video_size, self.area.get_allocated_width(), self.area.get_allocated_height())
        if (self.shape.get_property("scale-x"), self.shape.get_property("scale-y")) != (sx, sy):
            self.shape.set_property("scale-x", sx)
            self.shape.set_property("scale-y", sy)

    def learn_size(self) -> None:
        """the decoded picture's size, from what reached the sink"""
        pad = self.sink.get_static_pad("sink") if self.sink else None
        caps = pad.get_current_caps() if pad else None
        if caps and caps.get_size():
            st = caps.get_structure(0)
            ok_w, w = st.get_int("width")
            ok_h, h = st.get_int("height")
            ok_p, num, den = st.get_fraction("pixel-aspect-ratio")
            if ok_w and ok_h:
                self.video_size = (round(w * num / den) if ok_p and den else w, h)
                self.fit()

    def on_message(self, _bus, m) -> None:
        if m.src is not self.pipe and m.type not in (Gst.MessageType.ERROR, Gst.MessageType.EOS):
            return
        if m.type == Gst.MessageType.ASYNC_DONE and self.first:
            self.first = False                           # play as one endless segment: no EOS at the end
            self.learn_size()
            self.pipe.seek(1.0, Gst.Format.TIME, Gst.SeekFlags.FLUSH | Gst.SeekFlags.SEGMENT,
                           Gst.SeekType.SET, 0, Gst.SeekType.NONE, 0)
            if not self.paused:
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

    def apply_pause(self) -> None:
        if self.pipe and not self.first:
            self.pipe.set_state(Gst.State.PAUSED if self.paused else Gst.State.PLAYING)

    def stop(self) -> None:
        if self.pipe:
            self.pipe.get_bus().remove_signal_watch()
            self.pipe.set_state(Gst.State.NULL)
            self.pipe = None
        self.overlay = self.shape = None

    def close(self) -> None:
        self.stop()
        self.win.destroy()


class Player(Gtk.Application):
    def __init__(self) -> None:
        super().__init__(application_id=paths.PLAYER_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.screens: list[Screen] = []
        self.path, self.error, self.decoder, self.va_node = None, None, "cpu", None
        self.user_paused = self.watch_all = self.windowed = False
        self.covered: set[int] = set()                  # monitors the watcher paused (a window covers them)
        self._rebuild = 0
        self._layout: list[tuple] = []

    @property
    def paused(self) -> bool:
        """paused on every monitor"""
        return self.user_paused or self.watch_all or (bool(self.screens) and
                                                      all(s.index in self.covered for s in self.screens))

    def state(self) -> str:
        return "stopped" if not self.screens else "error" if self.error else \
            "user-paused" if self.user_paused else "paused" if self.paused else "playing"

    def publish(self) -> None:
        """what the player is doing, for the watcher and the Settings app (one cheap file read):
        state, file, pid, decoder, the monitors the watcher paused, and where each monitor is"""
        covered = sorted(s.index for s in self.screens if self.watch_all or s.index in self.covered)
        lines = [self.state(), self.path or "", str(os.getpid()), self.decoder,
                 "covered " + " ".join(str(i) for i in covered)]
        lines += [f"monitor {s.index} " + " ".join(str(v) for v in s.geometry) for s in self.screens]
        try:
            os.makedirs(paths.RUNTIME, mode=0o700, exist_ok=True)
            write_text(paths.PLAYER_STATUS, "\n".join(lines) + "\n")
        except OSError:
            pass

    def set_pause(self, who: str, on: bool, monitors: set[int] | None = None) -> None:
        if who == "user":
            self.user_paused = on
            if not self.windowed:
                PLAYER.remember(user_paused=on)
        elif monitors is not None:
            self.watch_all, self.covered = False, set(monitors)
        else:
            self.watch_all = on
            if not on:
                self.covered = set()
        for s in self.screens:
            s.apply_pause()
        self.publish()

    def do_startup(self) -> None:
        Gtk.Application.do_startup(self)
        # the same commands as actions, so the watcher can send them over D-Bus without starting Python
        for name, who, on in (("pause", "watch", True), ("resume", "watch", False),
                              ("user-pause", "user", True), ("user-resume", "user", False)):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda _a, _p, w=who, o=on: self.screens and self.set_pause(w, o))
            self.add_action(action)
        action = Gio.SimpleAction.new("cover", GLib.VariantType.new("s"))
        action.connect("activate", lambda _a, p: self.screens and self.set_pause("watch", True, parse_monitors(
            p.get_string())))
        self.add_action(action)
        display = Gdk.Display.get_default()
        for signal in ("monitor-added", "monitor-removed"):
            display.connect(signal, lambda *_: self.monitors_changed())
        Gdk.Screen.get_default().connect("monitors-changed", lambda *_: self.monitors_changed())

    def do_shutdown(self) -> None:
        try:
            os.remove(paths.PLAYER_STATUS)
        except OSError:
            pass
        Gtk.Application.do_shutdown(self)

    # ---------------------------------------------------------------- monitors
    def make_screens(self) -> None:
        self._layout = self.layout()
        display = Gdk.Display.get_default()
        monitors = [display.get_monitor(i) for i in range(display.get_n_monitors())]
        if self.windowed:
            monitors = monitors[:1]
        self.screens = [Screen(self, i, m, self.windowed) for i, m in enumerate(monitors)]

    def monitors_changed(self) -> None:
        """a monitor was plugged in, removed, or changed size: wait for the change to settle, then
        give every monitor of the new layout its window"""
        if not self.screens or self.windowed:
            return
        if self._rebuild:
            GLib.source_remove(self._rebuild)
        self._rebuild = GLib.timeout_add(800, self.rebuild)

    def layout(self) -> list[tuple]:
        display = Gdk.Display.get_default()
        out = []
        for i in range(display.get_n_monitors()):
            m = display.get_monitor(i)
            g = m.get_geometry()
            out.append((g.x, g.y, g.width, g.height, m.get_scale_factor()))
        return out

    def rebuild(self) -> bool:
        self._rebuild = 0
        if self.layout() == self._layout:
            return GLib.SOURCE_REMOVE                   # a signal without a real change (seen at start-up)
        for s in self.screens:
            s.close()
        self.covered = set()                            # monitor numbers changed: the watcher sends anew
        self.make_screens()
        for s in self.screens:
            s.play(self.path)
        print(f"player: {len(self.screens)} monitor(s)", flush=True)
        self.publish()
        return GLib.SOURCE_REMOVE

    # ---------------------------------------------------------------- commands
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
                    else PLAYER.state().get("decoder", "auto")
                self.decoder, self.va_node = choose_decoder(wanted)
                set_ranks(self.decoder, self.va_node)
                self.make_screens()
                self.hold()
            self.path, self.error = path, None
            if not self.windowed:
                PLAYER.remember(video=path)
            for s in self.screens:
                s.play(path)
            self.publish()
        elif cmd in ("pause", "resume", "user-pause", "user-resume") and self.screens:
            self.set_pause("user" if cmd.startswith("user-") else "watch", cmd.endswith("pause"))
        elif cmd == "cover" and self.screens:
            self.set_pause("watch", True, parse_monitors(a[1] if len(a) > 1 else ""))
        elif cmd == "status":
            cl.print_literal(f"{self.state()} {self.path or ''}\n")
            for s in self.screens:                       # counted since the last loop point
                stats = s.stats()
                if stats:
                    _ok, shown = stats.get_uint64("rendered")
                    _ok, late = stats.get_uint64("dropped")
                    cl.print_literal(f"monitor {s.index}: {'paused' if s.paused else 'playing'}, "
                                     f"frames shown {shown}, skipped {late}\n")
        elif cmd == "quit":
            for s in self.screens:
                s.stop()
            self.quit()
        elif not self.screens:
            cl.printerr_literal(__doc__)
            return 1
        return 0


def parse_monitors(text: str) -> set[int]:
    return {int(w) for w in re.split(r"[,\s]+", text) if w.isdigit()}


def main(args: list[str]) -> int:
    if not args or args[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    os.environ.setdefault("GST_GL_PLATFORM", "egl")      # EGL takes the decoder's frames without a copy
    os.environ.setdefault("GST_GL_WINDOW", "x11")

    Gst.init(None)
    return Player().run(["animated-wallpaper-player"] + args)
