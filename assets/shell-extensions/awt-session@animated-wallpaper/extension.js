// Animated Wallpaper Session
//
// Four small jobs for the Animated Wallpaper app (src/model/appcolors.py installs this extension):
//
// 1. Live window colours.  GTK4/libadwaita apps take a theme's exact window colours from per-accent
//    colour files kept by the app.  GLib finds them through the G_RESOURCE_OVERLAYS environment variable,
//    which an app must have when it starts.  Apps opened from the dock, the app grid or search inherit
//    the shell's environment, so setting the variable here makes it reach them without logging out.
//    The app writes the folder into the file "overlay-dir" next to this script; without it, this job
//    is off.  The shell itself is not affected.
//
// 2. Windows on Wayland.  The pause watcher pauses the wallpaper on a monitor that an opaque maximized
//    or fullscreen window fills.  In an X11 session it sees the windows itself; in a Wayland session it
//    cannot, so this extension writes them to <runtime-dir>/windows, one line per such window on the
//    current workspace:  x y width height app-id  (frame rectangle in device pixels).
//
// 3. See-through windows on Wayland.  The app writes "window-opacity" next to this script, one line per
//    app:  <app id or window class, lower case> <alpha 1-255>  (for VS Code it copies GlassIt's
//    glassit.alpha: GlassIt sets the X11 opacity property, which a Wayland window does not have).  The
//    alpha goes on the window's contents, as Mutter does for that X11 property, so the shell's own
//    open and close animations are left alone.  X11 windows keep whatever their app sets.
//
// 4. Desktop icons above the wallpaper.  The wallpaper player and the desktop icons (Desktop Icons NG)
//    are both desktop windows at the bottom of the stack.  The icons' window is transparent, and its
//    extension lowers it under everything whenever it is raised: under the player too, which hides the
//    icons.  Whenever the stack changes, any player window that has another desktop window below it is
//    lowered again (the icons' extension only reacts to its own window being raised, so they never fight).
//    Both must be in the same layer of the stack: the player does not ask to be "kept below", which
//    would put it in the layer above the icons.
//    The bottom of the stack is written to <runtime-dir>/desktop-stack (bottom first:  type layer title)
//    for animated-wallpaper doctor.
//
// It draws nothing.
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import Meta from 'gi://Meta';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const PREFIX = '/org/gnome/Adwaita/styles';
const PLAYER_TITLE = 'Animated wallpaper';      // the player's desktop windows (src/service/player.py)

// every window, the desktop icons' included: Desktop Icons NG replaces global.get_window_actors() with
// one that leaves its own window out
function allWindows() {
    return global.display.list_all_windows?.() ??
        global.window_group.get_children().map(a => a.meta_window).filter(Boolean);
}

function readNote(path) {
    try {
        const [ok, bytes] = GLib.file_get_contents(path);
        return ok ? new TextDecoder().decode(bytes).trim() : '';
    } catch (e) {
        return '';
    }
}

export default class AwtSession extends Extension {
    enable() {
        this._setOverlay();
        this._runtime = readNote(GLib.build_filenamev([this.path, 'runtime-dir'])) ||
            GLib.build_filenamev([GLib.get_user_runtime_dir(), 'animated-wallpaper']);
        // GNOME 50 dropped is_wayland_compositor(): it is always Wayland there
        if (Meta.is_wayland_compositor?.() ?? true)
            this._watchWindows();
        this._watchOpacity();
        this._restackId = global.display.connect('restacked', () => this._lowerPlayer());
        this._lowerPlayer();
    }

    // ---------------------------------------------------------------- the wallpaper under the desktop icons
    _lowerPlayer() {
        if (this._lowering)
            return;
        this._lowering = true;
        try {
            const windows = global.display.sort_windows_by_stacking(allWindows());   // bottom to top
            let other = false;                  // a desktop window that is not the player lies below
            for (const w of windows) {
                if (w.get_window_type() !== Meta.WindowType.DESKTOP)
                    continue;
                if (w.get_title() !== PLAYER_TITLE) {
                    other = true;
                    this._followRaises(w);
                } else if (other) {
                    w.lower();
                }
            }
            this._writeStack();
        } catch (e) {
            console.error(`awt-session: ${e}`);
        }
        this._lowering = false;
    }

    // The icons' extension lowers its window from its own handler of the window's 'raised' signal.  Put
    // the wallpaper back under it from a handler that runs right after that one, in the same moment,
    // before GNOME draws or moves the pointer focus: waiting for 'restacked' let the wallpaper cover
    // the icons for a moment each time (hovering an icon raises its window, so it flickered).
    _followRaises(w) {
        this._raiseHooks ??= new Map();
        if (this._raiseHooks.has(w))
            return;
        this._raiseHooks.set(w, w.connect_after('raised', () => this._lowerPlayer()));
        w.connect('unmanaged', () => this._raiseHooks?.delete(w));
    }

    _writeStack() {
        const windows = global.display.sort_windows_by_stacking(allWindows());
        const lines = windows.slice(0, 8).map(w => {        // the bottom few: the desktop windows
            const type = Object.keys(Meta.WindowType).find(k => Meta.WindowType[k] === w.get_window_type());
            return `${type ?? w.get_window_type()} ${w.get_layer?.() ?? '?'} ${w.get_title() ?? ''}`;
        });
        const text = lines.join('\n') + '\n';
        if (text === this._lastStack)
            return;
        this._lastStack = text;
        GLib.mkdir_with_parents(this._runtime, 0o700);
        GLib.file_set_contents(GLib.build_filenamev([this._runtime, 'desktop-stack']), text);
    }

    // ---------------------------------------------------------------- see-through windows (Wayland)
    _watchOpacity() {
        const note = Gio.File.new_for_path(GLib.build_filenamev([this.path, 'window-opacity']));
        this._opacityMonitor = note.monitor_file(Gio.FileMonitorFlags.NONE, null);
        this._opacityMonitor.connect('changed', () => this._readOpacity());
        this._opacityCreated = global.display.connect('window-created', (_d, w) => {
            const actor = w.get_compositor_private();
            if (actor)                  // its contents exist once the first frame is drawn
                actor.connect('first-frame', () => this._setOpacity(w));
        });
        this._readOpacity();
    }

    _readOpacity() {
        this._alpha = new Map();
        for (const line of readNote(GLib.build_filenamev([this.path, 'window-opacity'])).split('\n')) {
            const [id, alpha] = line.trim().split(/\s+/);
            const a = parseInt(alpha);
            if (id && a >= 1 && a <= 255)
                this._alpha.set(id.toLowerCase(), a);
        }
        for (const actor of global.get_window_actors())
            this._setOpacity(actor.meta_window);
    }

    _setOpacity(w) {
        try {
            if (!w || w.get_client_type() !== Meta.WindowClientType.WAYLAND)
                return;
            const content = w.get_compositor_private()?.get_first_child();
            if (!content)
                return;
            const ids = [w.get_wm_class(), w.get_gtk_application_id(), w.get_sandboxed_app_id?.()]
                .filter(Boolean).map(i => i.toLowerCase().replace(/\.desktop$/, ''));
            const alpha = ids.map(i => this._alpha?.get(i)).find(a => a) ?? 255;
            if (content.opacity !== alpha && (alpha !== 255 || content._awtOpacity))
                content.opacity = alpha;
            content._awtOpacity = alpha !== 255;
        } catch (e) {
            console.error(`awt-session: ${e}`);
        }
    }

    _setOverlay() {
        try {
            const dir = readNote(GLib.build_filenamev([this.path, 'overlay-dir']));
            if (!dir)
                return;
            const entry = `${PREFIX}=${dir}`;
            const cur = GLib.getenv('G_RESOURCE_OVERLAYS') ?? '';
            if (!cur.split(':').includes(entry))
                GLib.setenv('G_RESOURCE_OVERLAYS', cur ? `${cur}:${entry}` : entry, true);
            // tell the theme tools that this shell now passes the variable on (they cannot read it
            // from outside: a variable set after start-up is not visible in /proc)
            const run = GLib.build_filenamev([GLib.get_user_runtime_dir(), 'animated-wallpaper']);
            GLib.mkdir_with_parents(run, 0o700);
            const pid = new Gio.Credentials().get_unix_pid();
            GLib.file_set_contents(GLib.build_filenamev([run, 'shell-env']), `${pid}\n${GLib.getenv('G_RESOURCE_OVERLAYS')}\n`);
        } catch (e) {
            console.error(`awt-session: ${e}`);
        }
    }

    // ---------------------------------------------------------------- windows (Wayland)
    _watchWindows() {
        this._signals = [];
        const on = (object, signal) => this._signals.push([object, object.connect(signal, () => this._queue())]);
        on(global.display, 'restacked');
        on(global.display, 'window-created');
        on(global.workspace_manager, 'active-workspace-changed');
        on(global.window_manager, 'size-change');
        on(global.window_manager, 'minimize');
        on(global.window_manager, 'unminimize');
        on(global.window_manager, 'destroy');
        // maximize/fullscreen changes and moves that send no signal above: a slow look as well
        this._poll = GLib.timeout_add_seconds(GLib.PRIORITY_LOW, 2, () => {
            this._write();
            return GLib.SOURCE_CONTINUE;
        });
        this._write();
    }

    _queue() {
        if (this._pending)
            return;
        this._pending = GLib.timeout_add(GLib.PRIORITY_LOW, 150, () => {
            this._pending = 0;
            this._write();
            return GLib.SOURCE_REMOVE;
        });
    }

    _write() {
        const workspace = global.workspace_manager.get_active_workspace();
        const lines = [];
        for (const actor of global.get_window_actors()) {
            const w = actor.meta_window;
            if (!w || w.minimized || w.get_window_type() !== Meta.WindowType.NORMAL)
                continue;
            if (!w.is_on_all_workspaces() && w.get_workspace() !== workspace)
                continue;
            // GNOME 45-48: get_maximized() flags; later versions: is_maximized()
            const flags = Meta.MaximizeFlags;
            const maximized = w.get_maximized && flags ? w.get_maximized() === flags.BOTH : !!w.is_maximized?.();
            if (!maximized && !w.is_fullscreen())
                continue;
            const r = w.get_frame_rect();
            const id = (w.get_gtk_application_id() || w.get_wm_class() || 'unknown').replace(/\s+/g, '_');
            lines.push(`${r.x} ${r.y} ${r.width} ${r.height} ${id}`);
        }
        const text = lines.join('\n') + (lines.length ? '\n' : '');
        if (text === this._last)
            return;
        this._last = text;
        try {
            GLib.mkdir_with_parents(this._runtime, 0o700);
            GLib.file_set_contents(GLib.build_filenamev([this._runtime, 'windows']), text);
        } catch (e) {
            console.error(`awt-session: ${e}`);
        }
    }

    disable() {
        // The live-colour variable is left in place on purpose: it only points at a folder of colour
        // files, and with the themes removed that folder is empty.  (The extension stays enabled on the
        // lock screen so apps opened right after unlocking still get it.)
        for (const [object, id] of this._signals ?? [])
            object.disconnect(id);
        this._signals = [];
        if (this._restackId)
            global.display.disconnect(this._restackId);
        this._restackId = 0;
        for (const [w, id] of this._raiseHooks ?? [])
            w.disconnect(id);
        this._raiseHooks = null;
        if (this._opacityCreated)
            global.display.disconnect(this._opacityCreated);
        this._opacityMonitor?.cancel();
        this._opacityCreated = 0;
        this._opacityMonitor = null;
        this._alpha = new Map();
        for (const actor of global.get_window_actors())
            this._setOpacity(actor.meta_window);           // back to fully opaque
        if (this._poll)
            GLib.source_remove(this._poll);
        if (this._pending)
            GLib.source_remove(this._pending);
        this._poll = this._pending = 0;
    }
}
