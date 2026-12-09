"""
Run a program on a separate, invisible Windows desktop.

A Windows "desktop" is a workspace with its own windows. Only one (the
user's) is ever shown on the monitor; programs started on another desktop
can never appear on screen, flash, or take the keyboard from the user.
Emulators run there so recordings never interrupt anyone's work.

Talking to windows on that desktop (screenshots, key messages) has to be
done from a thread that has joined it: use `on_desktop(fn)`.
"""
import ctypes
import ctypes.wintypes as wt
import queue
import threading

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
user32.CreateDesktopW.restype = wt.HANDLE
user32.OpenDesktopW.restype = wt.HANDLE

NAME = "harlock_capture"  # Yamato games 1-4 "yamato_capture".."yamato4_capture", Gatchaman "gatchaman_capture"
GENERIC_ALL = 0x10000000


class STARTUPINFO(ctypes.Structure):
    _fields_ = [("cb", wt.DWORD), ("lpReserved", wt.LPWSTR), ("lpDesktop", wt.LPWSTR),
                ("lpTitle", wt.LPWSTR), ("dwX", wt.DWORD), ("dwY", wt.DWORD),
                ("dwXSize", wt.DWORD), ("dwYSize", wt.DWORD), ("dwXCountChars", wt.DWORD),
                ("dwYCountChars", wt.DWORD), ("dwFillAttribute", wt.DWORD), ("dwFlags", wt.DWORD),
                ("wShowWindow", wt.WORD), ("cbReserved2", wt.WORD), ("lpReserved2", ctypes.c_void_p),
                ("hStdInput", wt.HANDLE), ("hStdOutput", wt.HANDLE), ("hStdError", wt.HANDLE)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", wt.HANDLE), ("hThread", wt.HANDLE),
                ("dwProcessId", wt.DWORD), ("dwThreadId", wt.DWORD)]


def desktop_handle():
    h = user32.OpenDesktopW(NAME, 0, False, GENERIC_ALL)
    if not h:
        h = user32.CreateDesktopW(NAME, None, None, 0, GENERIC_ALL, None)
    if not h:
        raise ctypes.WinError()
    return h


class HiddenProcess:
    """Minimal Popen-like wrapper for a process started on the hidden desktop."""

    def __init__(self, args, cwd=None, env=None):
        desktop_handle()  # make sure it exists
        si = STARTUPINFO()
        si.cb = ctypes.sizeof(si)
        si.lpDesktop = "WinSta0\\" + NAME
        pi = PROCESS_INFORMATION()
        cmd = " ".join(f'"{a}"' if " " in a or not a else a for a in args)
        env_block = None
        flags = 0
        if env is not None:
            env_block = ctypes.create_unicode_buffer("\0".join(f"{k}={v}" for k, v in env.items()) + "\0\0")
            flags |= 0x00000400  # CREATE_UNICODE_ENVIRONMENT
        ok = kernel32.CreateProcessW(None, ctypes.create_unicode_buffer(cmd), None, None, False, flags,
                                     env_block, cwd, ctypes.byref(si), ctypes.byref(pi))
        if not ok:
            raise ctypes.WinError()
        kernel32.CloseHandle(pi.hThread)
        self._h = pi.hProcess
        self.pid = pi.dwProcessId

    def poll(self):
        code = wt.DWORD()
        kernel32.GetExitCodeProcess(self._h, ctypes.byref(code))
        return None if code.value == 259 else code.value  # 259 = STILL_ACTIVE

    def wait(self, timeout=None):
        kernel32.WaitForSingleObject(self._h, 0xFFFFFFFF if timeout is None else int(timeout * 1000))
        return self.poll()

    def terminate(self):
        kernel32.TerminateProcess(self._h, 1)

    kill = terminate


class _DesktopThread:
    """One worker thread joined to the hidden desktop; runs calls for us."""

    def __init__(self):
        self.q = queue.Queue()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        if not user32.SetThreadDesktop(desktop_handle()):
            raise ctypes.WinError()
        while True:
            fn, box = self.q.get()
            try:
                box.put((True, fn()))
            except Exception as e:  # pass errors back to the caller
                box.put((False, e))

    def call(self, fn):
        box = queue.Queue()
        self.q.put((fn, box))
        ok, val = box.get()
        if not ok:
            raise val
        return val


_worker = None


def on_desktop(fn):
    """Run fn() on a thread attached to the hidden desktop and return its result."""
    global _worker
    if _worker is None:
        _worker = _DesktopThread()
    return _worker.call(fn)
