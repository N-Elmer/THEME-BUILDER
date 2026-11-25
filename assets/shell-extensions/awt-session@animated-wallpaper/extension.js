// Animated Wallpaper Session
//
// GTK4/libadwaita apps take a theme's exact window colours from per-accent colour files kept by the
// Animated Wallpaper app (see src/model/appcolors.py).  The app writes the folder's path into the file
// "overlay-dir" next to this script when it installs the extension.  GLib finds the colour files
// through the G_RESOURCE_OVERLAYS environment variable, which an app must have when it starts.
// Apps opened from the dock, the app grid or search inherit the shell's environment, so setting the
// variable here makes it reach them without logging out.  The shell itself is not affected.
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const PREFIX = '/org/gnome/Adwaita/styles';

export default class AwtSession extends Extension {
    enable() {
        try {
            const [ok, bytes] = GLib.file_get_contents(GLib.build_filenamev([this.path, 'overlay-dir']));
            const dir = ok ? new TextDecoder().decode(bytes).trim() : '';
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

    disable() {
        // Nothing to undo on purpose: the variable only points at a folder of colour files.  With the
        // themes removed that folder is empty and apps fall back to their built-in colours.
        // (Stays enabled on the lock screen so apps opened right after unlocking still get it.)
    }
}
