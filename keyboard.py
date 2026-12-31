"""On-screen keyboard with large, widely spaced keys that types into the app you are using."""
import ctypes, os, threading, time
import tkinter as tk
from ctypes import wintypes
import onboarding as o

ULONG_PTR = ctypes.c_size_t
class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]
class MOUSEINPUT(ctypes.Structure):          # only here so INPUT has the size Windows expects
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]
class _U(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]
class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]

SPECIAL = {"⌫": 0x08, "Enter": 0x0D, "Space": 0x20, "←": 0x25, "→": 0x27}
LETTERS = ["qwertyuiop", "asdfghjkl", ["Shift", *"zxcvbnm", "⌫"],
           ["123", ",", "Space", ".", "←", "→", "Enter", "Move", "Hide"]]
SYMBOLS = ["1234567890", "@#$%&-+()", ["!", "?", '"', "'", ":", ";", "/", "=", "⌫"],
           ["ABC", ",", "Space", ".", "←", "→", "Enter", "Move", "Hide"]]
WIDE = {"Space": 3.5, "Enter": 1.6, "Shift": 1.5, "⌫": 1.5}

def send(vk=0, scan=0, flags=0):
    for up in (0, 0x0002):
        event = INPUT(1, _U(ki=KEYBDINPUT(vk, scan, flags | up, 0, 0)))
        ctypes.windll.user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(INPUT))

def editable(auto, c):
    """Can you type into this focused item?"""
    kind = c.ControlTypeName
    if kind not in ("EditControl", "DocumentControl", "ComboBoxControl"): return False
    value = c.GetPattern(auto.PatternId.ValuePattern)
    if value: return not value.IsReadOnly        # web pages and locked fields are read-only
    return kind != "ComboBoxControl"             # Notepad and Word report no value

class Watcher:
    """Watches which item has the text cursor (Windows UI Automation), on its own thread."""
    def __init__(self):
        self.focus, self.active = (None, False), False       # (which item, can type there)
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        try:
            import uiautomation as auto
            with auto.UIAutomationInitializerInThread():
                while True:
                    time.sleep(.25)
                    if not self.active: continue
                    try:
                        c = auto.GetFocusedControl()
                        if c and c.ProcessId != os.getpid():
                            self.focus = (tuple(c.GetRuntimeId()), editable(auto, c))
                    except Exception:
                        pass                     # the window closed while we were asking
        except Exception:
            pass                                 # no detection: the Keyboard button still works

def no_focus(w):
    """Clicking this window must not take focus away from the app you are using."""
    w.update_idletasks()
    try:
        u32 = ctypes.windll.user32
        hwnd = u32.GetAncestor(w.winfo_id(), 2)
        u32.SetWindowLongW(hwnd, -20, u32.GetWindowLongW(hwnd, -20) | 0x08000000 | 0x80)
    except (AttributeError, OSError):
        pass

class Keyboard:
    def __init__(self, root):
        self.root, self.win, self.target = root, None, None
        self.shift = self.symbols = self.top = False
        self.collapsed, self.seen, self.watcher = True, None, None

    def sync(self, wanted):
        """Called every tick: show or remove the keyboard, and remember where to type."""
        if self.watcher: self.watcher.active = wanted
        if not wanted:
            if self.win: self.win.destroy(); self.win = None
            self.collapsed, self.seen = True, None
            return
        if not self.watcher: self.watcher = Watcher()
        self.watcher.active = True
        if not self.win: self.open()
        # open or close only when the text cursor moves, so Hide and Keyboard are respected
        if self.watcher.focus != self.seen:
            self.seen = self.watcher.focus
            if self.collapsed == self.seen[1]:
                self.collapsed = not self.seen[1]; self.draw()
        u32 = ctypes.windll.user32
        hwnd, pid = u32.GetForegroundWindow(), wintypes.DWORD()
        u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value != os.getpid(): self.target = hwnd

    def open(self):
        self.win = w = tk.Toplevel(self.root)
        w.withdraw(); w.overrideredirect(True); w.attributes("-topmost", True)
        self.canvas = tk.Canvas(w, highlightthickness=0, cursor="hand2")
        self.canvas.pack(fill="both", expand=True)
        self.draw()
        w.update_idletasks()
        no_focus(w)
        w.deiconify()

    def draw(self):
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        rows = [["Keyboard"]] if self.collapsed else (SYMBOLS if self.symbols else LETTERS)
        width, height = (sw // 7, sh // 11) if self.collapsed else (int(sw * .96), int(sh * .46))
        x, y = (sw - width) // 2, 0 if self.top else sh - height - sh // 18     # stay above the taskbar
        self.win.geometry(f"{width}x{height}+{x}+{y}")
        c = self.canvas; c.delete("all"); c.config(bg=o.BG)
        gap = max(sh // 60, 10)                 # big gaps make wrong keys much less likely
        kh = (height - gap * (len(rows) + 1)) / len(rows)
        unit = (width - gap) / max(sum(WIDE.get(k, 1) for k in r) for r in rows)
        for i, row in enumerate(rows):
            kx = (width - unit * sum(WIDE.get(k, 1) for k in row)) / 2
            ky = gap + i * (kh + gap)
            for key in row:
                kw = unit * WIDE.get(key, 1)
                on = key == "Shift" and self.shift
                label = key.upper() if self.shift and len(key) == 1 else key
                tag = f"k{i}_{int(kx)}"
                box = c.create_rectangle(kx + gap / 2, ky, kx + kw - gap / 2, ky + kh, width=2,
                                         fill=o.TEXT if on else o.PANEL, outline=o.LINE, tags=tag)
                c.create_text(kx + kw / 2, ky + kh / 2, text=label, fill=o.BG if on else o.TEXT,
                              font=("Segoe UI Semibold", -int(kh * (.36 if len(key) == 1 else .22))), tags=tag)
                c.tag_bind(tag, "<Button-1>", lambda e, k=key, b=box: self.press(k, b))
                kx += kw

    def press(self, key, box):
        if key in ("Keyboard", "Hide"): self.collapsed = key == "Hide"
        elif key == "Shift": self.shift = not self.shift
        elif key in ("123", "ABC"): self.symbols = key == "123"
        elif key == "Move": self.top = not self.top
        else:
            if self.target: ctypes.windll.user32.SetForegroundWindow(self.target)
            if key in SPECIAL: send(vk=SPECIAL[key])
            else: send(scan=ord(key.upper() if self.shift else key), flags=0x0004)
            if not (self.shift and len(key) == 1):
                self.canvas.itemconfig(box, fill=o.LINE)          # brief flash: the key registered
                return self.win.after(150, lambda: self.win and self.draw())
            self.shift = False
        self.draw()
