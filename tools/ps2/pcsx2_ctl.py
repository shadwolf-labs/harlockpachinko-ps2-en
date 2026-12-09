#!/usr/bin/env python3
"""
Drive the private PCSX2 copy (captures/pcsx2, prepared by pcsx2_setup.py)
invisibly. Game-independent.

  - PCSX2 runs on a separate, invisible Windows desktop: it never appears on
    the user's screen, never takes the keyboard, never steals focus.
  - Pad buttons are pressed by posting key messages straight to PCSX2's
    window (never SendInput / SetForegroundWindow).
  - Screenshots capture PCSX2's own window only (PrintWindow), never the
    rest of the screen.
  - Memory and save states go through PINE (pine.py).

Usage (command line, for quick tests):
  pcsx2_ctl.py run IMAGE --seconds N --shot OUT.png   start, wait, screenshot, stop
"""
import ctypes
import ctypes.wintypes as wt
import os
import struct
import sys
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "capture"))
import hidden_desktop  # noqa: E402
import pine  # noqa: E402
import pcsx2_setup  # noqa: E402

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
# Work in real pixels: with Windows display scaling, a DPI-unaware tool sees
# the window smaller than the picture it holds and screenshots get cut off.
try:
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # per-monitor v2
except (AttributeError, OSError):
    pass
WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
PCSX2_DIR = os.path.join(REPO, "captures", "pcsx2")

# PS2 button -> (virtual-key code, scancode, extended) for the keys that
# pcsx2_setup.KEYS maps to the pad.
_VK = {"Up": (0x26, 0x48, True), "Down": (0x28, 0x50, True), "Left": (0x25, 0x4B, True),
       "Right": (0x27, 0x4D, True), "K": (0x4B, 0x25, False), "L": (0x4C, 0x26, False),
       "J": (0x4A, 0x24, False), "I": (0x49, 0x17, False), "Return": (0x0D, 0x1C, False),
       "Backspace": (0x08, 0x0E, False), "Q": (0x51, 0x10, False), "E": (0x45, 0x12, False),
       "1": (0x31, 0x02, False), "3": (0x33, 0x04, False), "Z": (0x5A, 0x2C, False),
       "C": (0x43, 0x2E, False), "W": (0x57, 0x11, False), "S": (0x53, 0x1F, False),
       "A": (0x41, 0x1E, False), "D": (0x44, 0x20, False), "T": (0x54, 0x14, False),
       "G": (0x47, 0x22, False), "F": (0x46, 0x21, False), "H": (0x48, 0x23, False),
       "P": (0x50, 0x19, False), "O": (0x4F, 0x18, False), "V": (0x56, 0x2F, False)}


def _windows_of(pid):
    found = []

    def cb(hwnd, _):
        p = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid and user32.IsWindowVisible(hwnd):
            r = wt.RECT()
            user32.GetClientRect(hwnd, ctypes.byref(r))
            n = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            found.append((r.right * r.bottom, hwnd, buf.value))
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return sorted(found, reverse=True)


def _game_window(pid):
    """The window showing the game: the largest visible one that is not PCSX2's main (game list) window,
    whose title starts with "PCSX2". The main window can appear first and be larger (1313x833 seen), so
    picking simply the largest gave black screenshots."""
    wins = _windows_of(pid)
    game = [w for w in wins if w[0] > 0 and not w[2].startswith("PCSX2")]
    return (game or [w for w in wins if w[0] > 0] or [(0, None, "")])[0][1]


def write_png(path, w, h, rgb):
    rows = b"".join(b"\0" + rgb[y * w * 3:(y + 1) * w * 3] for y in range(h))

    def chunk(kind, body):
        c = kind + body
        return struct.pack(">I", len(body)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b""))


class Pcsx2:
    def __init__(self, image, port=pcsx2_setup.PORT, pcsx2_dir=PCSX2_DIR, extra=()):
        exe = os.path.join(pcsx2_dir, "pcsx2-qt.exe")
        args = [exe, "-batch", "-fastboot", *extra, "--", os.path.abspath(image)]
        self.port = port
        self.proc = hidden_desktop.HiddenProcess(args, cwd=pcsx2_dir)
        self.hwnd = None
        self.pine = None

    # ---------------------------------------------------------- lifecycle
    def wait_ready(self, timeout=180):
        """Wait until the game window exists and PINE answers."""
        end = time.time() + timeout
        while time.time() < end:
            if self.proc.poll() is not None:
                raise RuntimeError(f"PCSX2 exited (code {self.proc.poll()})")
            if self.pine is None:
                try:
                    self.pine = pine.Pine(self.port, timeout=2)
                except OSError:
                    self.pine = None
            self.hwnd = hidden_desktop.on_desktop(lambda: _game_window(self.proc.pid)) or self.hwnd
            if self.pine and self.hwnd:
                try:  # the game has booted once PINE can name it
                    if self.pine.status() == "running" and self.pine.game_id():
                        return
                except pine.PineError:
                    pass
            time.sleep(0.5)
        raise TimeoutError("PCSX2 did not become ready")

    def save_state(self, slot, wait=4.0):
        """Save a state through PINE; PCSX2 writes it in the background."""
        self.pine.save_state(slot)
        time.sleep(wait)

    def load_state(self, slot, wait=3.0):
        self.pine.load_state(slot)
        time.sleep(wait)

    def windows(self):
        return hidden_desktop.on_desktop(lambda: _windows_of(self.proc.pid))

    def stop(self):
        try:
            if self.pine:
                self.pine.close()
        finally:
            if self.proc.poll() is None:
                self.proc.terminate()
                self.proc.wait(10)

    # ---------------------------------------------------------- input
    def _post(self, key, up):
        vk, scan, ext = _VK[key]
        lparam = 1 | (scan << 16) | ((1 << 24) if ext else 0) | (((1 << 30) | (1 << 31)) if up else 0)
        hwnd = self.hwnd
        hidden_desktop.on_desktop(lambda: user32.PostMessageW(hwnd, 0x0101 if up else 0x0100, vk, lparam))

    def key(self, key, hold=0.15, after=0.4):
        """Tap a keyboard key (hotkeys: P pause, O fast-forward)."""
        self._post(key, False)
        time.sleep(hold)
        self._post(key, True)
        time.sleep(after)

    def press(self, *buttons, hold=0.15, after=0.4):
        """Press PS2 buttons together (names as in pcsx2_setup.KEYS)."""
        keys = [pcsx2_setup.KEYS[b] for b in buttons]
        for k in keys:
            self._post(k, False)
        time.sleep(hold)
        for k in reversed(keys):
            self._post(k, True)
        time.sleep(after)

    # ---------------------------------------------------------- pictures
    def shot(self, path):
        """Save a PNG of PCSX2's own window only."""
        self.hwnd = hidden_desktop.on_desktop(lambda: _game_window(self.proc.pid)) or self.hwnd
        hwnd = self.hwnd

        def grab():
            r = wt.RECT()
            user32.GetClientRect(hwnd, ctypes.byref(r))
            w, h = r.right, r.bottom
            hdc = user32.GetDC(hwnd)
            mdc = gdi32.CreateCompatibleDC(hdc)
            bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
            gdi32.SelectObject(mdc, bmp)
            user32.PrintWindow(hwnd, mdc, 3)  # client only + full GPU content

            class BIH(ctypes.Structure):
                _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                            ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                            ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG),
                            ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]
            bih = BIH(ctypes.sizeof(BIH), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
            buf = ctypes.create_string_buffer(w * h * 4)
            gdi32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bih), 0)
            gdi32.DeleteObject(bmp)
            gdi32.DeleteDC(mdc)
            user32.ReleaseDC(hwnd, hdc)
            return w, h, buf.raw

        w, h, bgrx = hidden_desktop.on_desktop(grab)
        rgb = bytearray(w * h * 3)
        rgb[0::3], rgb[1::3], rgb[2::3] = bgrx[2::4], bgrx[1::4], bgrx[0::4]
        write_png(path, w, h, bytes(rgb))
        return w, h


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2 or argv[0] != "run":
        print(__doc__)
        return 2
    seconds = float(argv[argv.index("--seconds") + 1]) if "--seconds" in argv else 20
    out = argv[argv.index("--shot") + 1] if "--shot" in argv else None
    p = Pcsx2(argv[1])
    try:
        p.wait_ready()
        print("PINE:", p.pine.version(), "| game:", p.pine.title(), p.pine.game_id(), "|", p.pine.status())
        print("windows:", [(t, a) for a, _h, t in p.windows()])
        time.sleep(seconds)
        if out:
            print("screenshot", p.shot(out), "->", out)
    finally:
        p.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
