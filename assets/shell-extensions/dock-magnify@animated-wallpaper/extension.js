// Dock Magnify: smooth proximity magnification for the Ubuntu Dock (dash-to-dock).
// Scales each dock icon with a Gaussian of its distance to the pointer and slides the
// neighbours apart so nothing overlaps. Paint-only transforms: no relayout while hovering.
import GLib from 'gi://GLib';
import Clutter from 'gi://Clutter';
import St from 'gi://St';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const DOCKING = 'file:///usr/share/gnome-shell/extensions/ubuntu-dock@ubuntu.com/docking.js';
const MAX_SCALE = 1.6;     // size of the icon right under the pointer
const SPREAD = 1.35;       // falloff, in icon sizes
const RESET_MS = 160;

export default class DockMagnify extends Extension {
    enable() {
        this._docks = new Map();
        this._DockManager = null;
        import(DOCKING).then(m => {
            this._DockManager = m.DockManager;
            this._scan();
        }).catch(e => {
            console.error('dock-magnify: cannot import the Ubuntu Dock module, using actor lookup', e);
            this._scan();
        });
        this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 3, () => {
            this._scan();
            return GLib.SOURCE_CONTINUE;
        });
    }

    disable() {
        if (this._timer)
            GLib.source_remove(this._timer);
        this._timer = 0;
        for (const [dock, st] of this._docks)
            this._detach(dock, st);
        this._docks.clear();
        this._DockManager = null;
    }

    _findByName() {
        const out = [];
        const walk = (a, depth) => {
            if (a.get_name?.() === 'dashtodockContainer' && a.dash)
                out.push(a);
            else if (depth < 4)
                a.get_children().forEach(c => walk(c, depth + 1));
        };
        walk(global.stage, 0);
        return out;
    }

    _scan() {
        let docks = [];
        try {
            docks = this._DockManager?.allDocks ?? [];
        } catch (e) {
            docks = [];
        }
        if (!docks.length) {
            try {
                docks = this._findByName();
            } catch (e) {
                docks = [];
            }
        }
        for (const [dock, st] of [...this._docks]) {
            if (!docks.includes(dock))
                this._detach(dock, st);
        }
        for (const dock of docks) {
            if (!this._docks.has(dock) && dock.dash)
                this._attach(dock);
            if (dock.dash)
                this._items(dock.dash).forEach(it => this._raiseLabel(dock, it.label));
        }
    }

    // Every dock tooltip lives in the same layer as the dock itself (the shell's top layer), stacked in
    // creation order. The Show Apps label is made while the dock is being built, and the dock takes the
    // top of the layer again whenever it is re-added to it (Ubuntu Dock does that when some of its
    // settings change, as a theme switch does): then the tooltips are drawn under the dock and the
    // magnified icons. Keep every label just above the dock (each scan, and while one is shown).
    _raiseLabel(dock, label) {
        try {
            const layer = dock.get_parent();
            if (label && layer && label.get_parent() === layer)
                layer.set_child_above_sibling(label, dock);
        } catch (e) {
            console.error('dock-magnify: cannot raise a dock label', e);
        }
    }

    _attach(dock) {
        const st = {ids: [], active: false, resetId: 0, pollId: 0};
        this._docks.set(dock, st);
        console.log(`dock-magnify: attached to a dock (${this._items(dock.dash).length} icons)`);
        const hoverActor = dock._box ?? dock;
        const start = () => {
            if (st.pollId)
                return;
            st.pollId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 16, () => {
                const [px, py] = global.get_pointer();
                const [x, y] = hoverActor.get_transformed_position();
                const [w, h] = hoverActor.get_transformed_size();
                if (px >= x - 2 && px < x + w + 2 && py >= y && py < y + h) {
                    try {
                        this._magnify(dock, st, [px, py]);
                    } catch (e) {
                        console.error('dock-magnify: magnify failed', e);
                        st.pollId = 0;
                        return GLib.SOURCE_REMOVE;
                    }
                    return GLib.SOURCE_CONTINUE;
                }
                st.pollId = 0;
                this._reset(dock, st, RESET_MS);
                return GLib.SOURCE_REMOVE;
            });
        };
        st.ids.push([hoverActor, hoverActor.connect('notify::hover', () => {
            if (hoverActor.hover)
                start();
        })]);
        st.ids.push([dock, dock.connect('captured-event', (_a, ev) => {
            const t = ev.type();
            if (t === Clutter.EventType.MOTION || t === Clutter.EventType.ENTER)
                start();
            return Clutter.EVENT_PROPAGATE;
        })]);
        st.ids.push([dock, dock.connect('destroy', () => {
            if (st.pollId)
                GLib.source_remove(st.pollId);
            this._docks.delete(dock);
        })]);
    }

    _detach(dock, st) {
        for (const [obj, id] of st.ids) {
            try {
                obj.disconnect(id);
            } catch (e) {}
        }
        if (st.resetId)
            GLib.source_remove(st.resetId);
        if (st.pollId)
            GLib.source_remove(st.pollId);
        st.pollId = 0;
        try {
            this._reset(dock, st, 0);
        } catch (e) {}
        this._docks.delete(dock);
    }

    _items(dash) {
        // app icons, plus the separator line between pinned and running apps (it has no .child)
        const items = dash._box.get_children().filter(c => c.visible && (c.child || c === dash._separator));
        const show = dash._showAppsIcon;
        if (show && show.visible && show.child)
            items.push(show);
        return items;
    }

    // the actor we transform: the icon inside its slot (the slot itself stays put, so measuring it is stable)
    _act(it) {
        return it.child ?? it;
    }

    // every actor between the icons and the dock that could clip what grows past its allocation
    _ancestors(dock, dash) {
        const out = [];
        for (let a = dash._box?.get_parent(); a && a !== dock.get_parent() && out.length < 8; a = a.get_parent())
            out.push(a);
        return out;
    }

    _pivot(side) {
        switch (side) {
        case St.Side.LEFT: return [0.0, 0.5];
        case St.Side.RIGHT: return [1.0, 0.5];
        case St.Side.TOP: return [0.5, 0.0];
        default: return [0.5, 1.0];
        }
    }

    _magnify(dock, st, [px, py]) {
        const dash = dock.dash;
        if (!dash || !dash._box)
            return;
        const vertical = !dash._isHorizontal;
        const items = this._items(dash);
        if (!items.length)
            return;
        if (!st.active) {
            st.active = true;
            console.log('dock-magnify: magnifying');
            if (st.clipView === undefined || st.clipRestored !== false)
                st.clipView = dash._boxContainer?.clip_to_view;
            st.clipRestored = false;
            if (dash._boxContainer && 'clip_to_view' in dash._boxContainer)
                dash._boxContainer.clip_to_view = false;
            // nothing may trim the swollen icons or their hover highlight
            st.gen = (st.gen ?? 0) + 1;                 // invalidates a pending restore from the last leave
            const known = new Map(st.unclipped ?? []);
            st.unclipped = this._ancestors(dock, dash).map(a => [a, known.has(a) ? known.get(a) : a.clip_to_allocation]);
            for (const [a] of st.unclipped)
                a.clip_to_allocation = false;
            // the bar widens ONCE to fit the largest icon and holds that width while the pointer is on it
            const bg0 = dash._background;
            if (bg0) {
                const [px0, py0] = this._pivot(dash._position);
                bg0.set_pivot_point(px0, py0);
                bg0.ease(vertical
                    ? {scale_x: MAX_SCALE, duration: 110, mode: Clutter.AnimationMode.EASE_OUT_QUAD}
                    : {scale_y: MAX_SCALE, duration: 110, mode: Clutter.AnimationMode.EASE_OUT_QUAD});
            }
        }
        for (const [a] of st.unclipped ?? [])
            a.remove_clip();                    // (the dock re-applies its slide clip on every relayout)
        const p = vertical ? py : px;
        const [ax, ay] = this._pivot(dash._position);
        const geo = items.map(it => {
            // from the allocation, not the painted position: our own transforms must not feed back
            const [ox, oy] = it.get_parent().get_transformed_position();
            const b = it.get_allocation_box();
            const [x, y, w, h] = [ox + b.x1, oy + b.y1, b.x2 - b.x1, b.y2 - b.y1];
            const len = vertical ? h : w;
            const c = (vertical ? y : x) + len / 2;
            const icon = dash.iconSize || len;
            const d = (p - c) / (icon * SPREAD);
            const s = 1 + (MAX_SCALE - 1) * Math.exp(-d * d);
            return {it, c, s, len, cross: vertical ? w : h, extra: (s - 1) * len};
        });
        // keep the stretched bar on screen: if the end icons would be pushed past the top/bottom
        // (or left/right) of the work area, damp the magnification just enough
        let sumExtra = geo.reduce((a, g) => a + g.extra, 0);
        try {
            const wa = Main.layoutManager.getWorkAreaForMonitor(dock.monitorIndex ?? Main.layoutManager.primaryIndex);
            const lo = vertical ? wa.y : wa.x;
            const hi = lo + (vertical ? wa.height : wa.width);
            const first = geo.reduce((a, g) => Math.min(a, g.c - g.len / 2), Infinity);
            const last = geo.reduce((a, g) => Math.max(a, g.c + g.len / 2), -Infinity);
            const room = Math.max(0, Math.min(first - lo, hi - last) - 14);
            if (sumExtra / 2 > room) {
                const k = sumExtra > 0 ? room / (sumExtra / 2) : 0;
                for (const g of geo) {
                    g.s = 1 + (g.s - 1) * k;
                    g.extra = (g.s - 1) * g.len;
                }
                sumExtra = geo.reduce((a, g) => a + g.extra, 0);
            }
        } catch (e) {}
        // the bar itself grows with its icons, like a macOS dock: wider by the biggest icon, and longer
        // by exactly the room the swollen icons take (icons spread symmetrically, so it grows from its centre)
        const bg = dash._background;
        if (bg) {
            const [bw, bh] = bg.get_size();
            const main = vertical ? bh : bw;
            const growM = main > 0 ? (main + sumExtra) / main : 1;
            if (vertical)
                bg.scale_y = growM;             // length follows the icons; width is held (set on entry)
            else
                bg.scale_x = growM;
        }
        for (const g of geo) {
            let shift = 0;
            for (const o of geo) {
                if (o !== g)
                    shift += Math.sign(g.c - o.c) * o.extra / 2;
            }
            const a = this._act(g.it);
            a.remove_all_transitions();
            a.set_pivot_point(ax, ay);
            a.set_scale(g.s, g.s);
            // across the bar: icons grow from the screen edge, so nudge each one to the middle of the
            // widened bar (the largest icon fills it; smaller ones sit centred, not hugging the edge).
            // Follows the bar's current width, so it glides in with the bar when the pointer enters.
            // The bar gains barCross*(barScale-1) across; this item gains cross*(s-1). Half the difference
            // keeps the item exactly where it sat relative to the bar's middle - which also centres the
            // narrow separator line, whose own width is much smaller than the bar's.
            const barScale = bg ? (vertical ? bg.scale_x : bg.scale_y) : MAX_SCALE;
            const barCross = bg ? (vertical ? bg.get_width() : bg.get_height()) : g.cross;
            const centre = (0.5 - (vertical ? ax : ay)) * (barCross * (barScale - 1) - g.cross * (g.s - 1));
            if (vertical) {
                a.translation_y = shift;
                a.translation_x = centre;
            } else {
                a.translation_x = shift;
                a.translation_y = centre;
            }
            // the tooltip is placed for the icon at its normal size, so it would sit on the widened bar:
            // move it past the bar's grown edge, level with the icon's new place
            const label = g.it.label;
            if (label?.visible) {
                this._raiseLabel(dock, label);
                const out = barCross * (barScale - 1) * (dash._position === St.Side.RIGHT ||
                    dash._position === St.Side.BOTTOM ? -1 : 1);
                label.translation_x = vertical ? out : shift;
                label.translation_y = vertical ? shift : out;
            }
        }
    }

    _queueCheck(dock, st) {
        if (st.resetId)
            GLib.source_remove(st.resetId);
        st.resetId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 60, () => {
            st.resetId = 0;
            const [px, py] = global.get_pointer();
            const [x, y] = dock.get_transformed_position();
            const [w, h] = dock.get_transformed_size();
            if (!(px >= x && px < x + w && py >= y && py < y + h))
                this._reset(dock, st, RESET_MS);
            return GLib.SOURCE_REMOVE;
        });
    }

    _reset(dock, st, ms) {
        const dash = dock.dash;
        if (!dash || !dash._box)
            return;
        for (const it of this._items(dash)) {
            if (it.label) {
                it.label.translation_x = 0;
                it.label.translation_y = 0;
            }
            const a = this._act(it);
            if (ms > 0) {
                a.ease({scale_x: 1, scale_y: 1, translation_x: 0, translation_y: 0,
                    duration: ms, mode: Clutter.AnimationMode.EASE_OUT_QUAD});
            } else {
                a.remove_all_transitions();
                a.set_scale(1, 1);
                a.translation_x = 0;
                a.translation_y = 0;
            }
        }
        const bg = dash._background;
        if (bg) {
            if (ms > 0) {
                bg.ease({scale_x: 1, scale_y: 1, duration: ms, mode: Clutter.AnimationMode.EASE_OUT_QUAD});
            } else {
                bg.remove_all_transitions();
                bg.set_scale(1, 1);
            }
        }
        if (st.active) {
            st.active = false;
            const gen = st.gen = (st.gen ?? 0) + 1;
            const restore = () => {
                // the pointer came back before the shrink finished: the new hover owns the clips now
                if (st.active || st.gen !== gen)
                    return GLib.SOURCE_REMOVE;
                if (dash._boxContainer && 'clip_to_view' in dash._boxContainer)
                    dash._boxContainer.clip_to_view = st.clipView ?? true;
                st.clipRestored = true;
                for (const [a, was] of st.unclipped ?? [])
                    a.clip_to_allocation = was;
                st.unclipped = [];
                dock._slider?.queue_relayout();     // the dock re-applies its own clip
                return GLib.SOURCE_REMOVE;
            };
            if (ms > 0)
                GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms + 20, restore);
            else
                restore();
        }
    }
}
