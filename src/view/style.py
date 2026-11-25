"""The Settings app's own style sheet.

Only libadwaita named colours (never defined here): the active theme supplies them, live.
"""

CSS = """
headerbar { box-shadow: inset 0 -1px alpha(@accent_color, 0.35); }
.title-big { font-size: 20px; font-weight: 800; letter-spacing: 3px; color: @accent_color; }
.subtitle-dim { color: alpha(@window_fg_color, 0.6); letter-spacing: 1px; }
list.boxed-list { border: 1px solid alpha(@accent_color, 0.22); border-radius: 14px; background-color: alpha(@accent_color, 0.05); }
row.activatable:hover { background-color: alpha(@accent_color, 0.08); }
.preferencesgroup > box > label.heading, preferencesgroup .heading { color: mix(@accent_color, @window_fg_color, 0.25); letter-spacing: 2px; }
.seg button { padding: 4px 12px; border: 1px solid alpha(@accent_color, 0.25); background: alpha(@accent_color, 0.06); color: @window_fg_color; }
.seg button:checked { background: @accent_bg_color; color: @accent_fg_color; border-color: mix(@accent_bg_color, @window_fg_color, 0.35); }
.seg button:hover { background: alpha(@accent_color, 0.18); }
.seg button:checked:hover { background: mix(@accent_bg_color, @window_fg_color, 0.12); }
button.pill-action { border: 1px solid alpha(@accent_color, 0.35); background: alpha(@accent_color, 0.08); color: @window_fg_color; }
button.pill-action:hover { background: alpha(@accent_color, 0.2); }
button.pill-action:disabled { color: alpha(@window_fg_color, 0.35); border-color: alpha(@accent_color, 0.15); }
button.destructive-action { background: alpha(@destructive_color, 0.18); color: @destructive_color; }
.status-on { color: @accent_color; font-weight: 700; }
.status-off { color: alpha(@window_fg_color, 0.45); }
.status-warn { color: @warning_color; font-weight: 700; }
.mono { font-family: monospace; font-size: 11px; color: alpha(@window_fg_color, 0.75); }
switch:checked { background-color: @accent_bg_color; }
.editor-frame { border: 1px solid alpha(@accent_color, 0.22); border-radius: 12px; background-color: alpha(@accent_color, 0.04); }
.editor-frame textview, .editor-frame textview text { background: none; color: @window_fg_color; }
.editor-frame:focus-within { border-color: alpha(@accent_color, 0.6); }
.placeholder { color: alpha(@window_fg_color, 0.4); }
.thumb { border: 1px solid alpha(@accent_color, 0.35); border-radius: 8px; background-color: alpha(@accent_color, 0.06); }
.tag { font-size: 11px; font-weight: 700; letter-spacing: 1px; padding: 1px 8px; border-radius: 9px;
       color: @accent_color; border: 1px solid alpha(@accent_color, 0.4); }
.unsaved { color: @warning_color; font-weight: 700; }
"""
