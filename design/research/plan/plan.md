# Plan

## Done (1.0.0)

- [x] Own wallpaper player (GStreamer, VA-API, zero-copy to OpenGL); no dependency on another app.
- [x] Themes as packs with one schema; no themes ship with the app.
- [x] MIT License, Elmer (N-Elmer); nothing proprietary in the app or its git history.
- [x] Theme Builder: AI builds, validation, staged install, rename, delete, continue and fix with AI.
- [x] Check of the live desktop against the active theme.
- [x] Project structure: core library (`src/model`), Settings app as views and controllers,
      services, drawing code, thin command line.
- [x] All locations in `src/paths.py`; no path of one particular computer anywhere.
- [x] Debian package (1.0.0; since 1.0.6 one package per distribution family inside the universal installer, `packaging/build_installer.sh`).
- [x] Migration from the pre-1.0 install (`animated-wallpaper migrate`).

## Next

See [todo.txt](../../../todo.txt): platform support, licensing, offline packaging, and the
verification that still needs a real login.
