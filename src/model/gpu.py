"""The graphics cards of this computer: which there are, which one drives the screen, and which EGL
device a wallpaper renderer should use.

Works for Intel, AMD and NVIDIA alike.  Cards are found through /sys/class/drm (no driver tool is
started: never nvidia-smi, which wakes the NVIDIA card and costs more than 20 W while it is awake).
EGL device numbers (what moderngl's device_index means) come from libEGL itself, so they are right
whatever order the kernel numbered the cards in this boot.

Standard library only.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import glob
import os

from src.files import read_text

VENDORS = {"0x8086": "intel", "0x1002": "amd", "0x10de": "nvidia"}
NAMES = {"intel": "Intel", "amd": "AMD", "nvidia": "NVIDIA"}


def _sys(path: str) -> str:
    try:
        return read_text(path).strip()
    except OSError:
        return ""


def gpus() -> list[dict]:
    """[{"node": "/dev/dri/renderD129", "card": "/dev/dri/card1", "vendor": "intel", "integrated": bool,
    "boot": bool}] for every graphics card with a render node.  integrated: the card is part of the
    processor (it uses the least power); boot: the card the firmware started the screen on."""
    out = []
    for node in sorted(glob.glob("/sys/class/drm/renderD*")):
        dev = os.path.realpath(os.path.join(node, "device"))
        vendor = VENDORS.get(_sys(os.path.join(dev, "vendor")), _sys(os.path.join(dev, "vendor")) or "unknown")
        cards = sorted(os.path.basename(c) for c in glob.glob(os.path.join(dev, "drm", "card*")))
        boot = _sys(os.path.join(dev, "boot_vga")) == "1"
        if vendor == "amd":            # an AMD processor's graphics has only a small carve-out of memory
            vram = _sys(os.path.join(dev, "mem_info_vram_total"))
            integrated = boot or (vram.isdigit() and int(vram) <= 2 << 30)
        else:
            integrated = vendor == "intel"
        out.append({"node": "/dev/dri/" + os.path.basename(node),
                    "card": "/dev/dri/" + cards[0] if cards else "",
                    "vendor": vendor, "integrated": integrated, "boot": boot})
    return out


def describe(gpu: dict) -> str:
    return NAMES.get(gpu["vendor"], gpu["vendor"]) + (" (integrated)" if gpu["integrated"] else "")


# ---------------------------------------------------------------- EGL devices
EGL_DRM_DEVICE_FILE_EXT = 0x3233
EGL_DRM_RENDER_NODE_FILE_EXT = 0x377C
EGL_PLATFORM_DEVICE_EXT = 0x313F


class _EGL:
    """libEGL's device functions (EGL_EXT_device_enumeration / _query / platform_device)"""

    def __init__(self) -> None:
        egl = self.lib = ctypes.CDLL(ctypes.util.find_library("EGL") or "libEGL.so.1")
        egl.eglGetProcAddress.restype = ctypes.c_void_p
        egl.eglGetProcAddress.argtypes = [ctypes.c_char_p]
        egl.eglInitialize.restype = ctypes.c_uint
        egl.eglInitialize.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)]
        egl.eglTerminate.argtypes = [ctypes.c_void_p]

        def proc(name, *types):
            address = egl.eglGetProcAddress(name)
            if not address:
                raise OSError(f"libEGL has no {name.decode()}")
            return ctypes.CFUNCTYPE(*types)(address)
        self.query_devices = proc(b"eglQueryDevicesEXT", ctypes.c_uint, ctypes.c_int,
                                  ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_int))
        self.query_string = proc(b"eglQueryDeviceStringEXT", ctypes.c_char_p, ctypes.c_void_p, ctypes.c_int)
        self.platform_display = proc(b"eglGetPlatformDisplayEXT", ctypes.c_void_p, ctypes.c_uint,
                                     ctypes.c_void_p, ctypes.c_void_p)

    def devices(self) -> list:
        count = ctypes.c_int()
        if not self.query_devices(0, None, ctypes.byref(count)) or count.value <= 0:
            return []
        devices = (ctypes.c_void_p * count.value)()
        if not self.query_devices(count.value, devices, ctypes.byref(count)):
            return []
        return list(devices)[:count.value]

    def path(self, device) -> str | None:
        # some drivers answer only one of the two (and NULL plus an EGL error for the other)
        node = self.query_string(device, EGL_DRM_RENDER_NODE_FILE_EXT) or \
            self.query_string(device, EGL_DRM_DEVICE_FILE_EXT)
        return node.decode() if node else None

    def starts(self, device) -> bool:
        """True when the device can be initialised (a card can have an entry from a driver that is not
        its own, which fails: Mesa's entry for an NVIDIA card)"""
        display = self.platform_display(EGL_PLATFORM_DEVICE_EXT, device, None)
        if not display:
            return False
        major, minor = ctypes.c_int(), ctypes.c_int()
        ok = bool(self.lib.eglInitialize(display, ctypes.byref(major), ctypes.byref(minor)))
        if ok:
            self.lib.eglTerminate(display)
        return ok


def _egl() -> _EGL | None:
    try:
        return _EGL()
    except (OSError, AttributeError):
        return None


def egl_devices() -> list[str | None]:
    """the DRM render node (or card) of each EGL device, in EGL's own order; None for a device that is
    not a graphics card (Mesa's software renderer).  Nothing is initialised: no card is woken."""
    egl = _egl()
    return [egl.path(d) for d in egl.devices()] if egl else []


def render_device(prefer: str = "auto") -> tuple[int, dict | None]:
    """(EGL device index, the card) for an offscreen renderer.
    prefer "fast": a separate graphics card if there is one (renders minutes faster), else the integrated
    one; "battery": the integrated card if there is one; "auto": battery while on battery, else fast.
    Only the chosen card's entries are tried (initialising a card wakes it).
    (0, None) when no card could be matched."""
    if prefer == "auto":
        prefer = "battery" if on_battery() else "fast"
    egl = _egl()
    if not egl:
        return 0, None
    by_path = {}
    for g in gpus():
        by_path[g["node"]] = g
        if g["card"]:
            by_path[g["card"]] = g
    devices = egl.devices()
    found = [(i, by_path.get(egl.path(d))) for i, d in enumerate(devices)]
    found = [(i, g) for i, g in found if g]
    if prefer == "battery":
        rank = lambda ig: (not ig[1]["integrated"], ig[0])
    else:
        rank = lambda ig: (ig[1]["integrated"], ig[1]["vendor"] != "nvidia", ig[0])
    for i, g in sorted(found, key=rank):
        if egl.starts(devices[i]):
            return i, g
    return 0, None


def on_battery() -> bool:
    """True when mains power is known to be off (a desktop without a battery is on mains)"""
    supplies = glob.glob("/sys/class/power_supply/*")
    mains = [s for s in supplies if _sys(os.path.join(s, "type")) == "Mains"]
    if not mains:
        return False
    return not any(_sys(os.path.join(s, "online")) == "1" for s in mains)
