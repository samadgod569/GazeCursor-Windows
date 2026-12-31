"""Click actions (left, right, double, drag, scroll) and the floating click menu."""
import time
import tkinter as tk
import onboarding as o
from keyboard import no_focus

NAMES = {"menu": "Use the click menu", "left": "Left click", "right": "Right click",
         "double": "Double click", "drag": "Drag and drop", "scroll": "Scroll", "none": "Nothing"}

class Actions:
    def __init__(self, app):
        self.app, self.win, self.choice = app, None, "left"
        self.dragging, self.scroll, self.scrolled = False, None, 0

    def mouse(self, *flags, data=0):
        for f in flags: self.app.u32.mouse_event(f, 0, 0, data, 0)

    def release(self):
        if self.dragging: self.mouse(4)
        self.dragging, self.scroll = False, None

    def own_window(self, x, y):
        """Is the cursor on our keyboard or click menu?"""
        for w in (self.win, self.app.keyboard.win):
            if w and 0 <= x - w.winfo_rootx() < w.winfo_width() and 0 <= y - w.winfo_rooty() < w.winfo_height():
                return True
        return False

    def gesture(self, kind, x, y):
        """kind is blink, long or dwell. Returns True if something happened."""
        action = self.app.cfg["act_" + kind]
        if action == "none": return False
        if self.dragging: self.mouse(4); self.dragging = False      # second gesture drops
        elif self.scroll: self.scroll = None                        # any gesture stops scrolling
        elif self.own_window(x, y): self.mouse(2, 4)                # our buttons: always a plain click
        else:
            if action == "menu":
                action, self.choice = self.choice, "left"           # one use, then back to left
                self.draw()
            if action == "left": self.mouse(2, 4)
            elif action == "right": self.mouse(8, 16)
            elif action == "double": self.mouse(2, 4, 2, 4)
            elif action == "drag": self.mouse(2); self.dragging = True
            elif action == "scroll": self.scroll = [x, y, False]
        return True

    def step_scroll(self, y, screen_height, now):
        """Look above or below the starting spot to scroll."""
        dy = y - self.scroll[1]
        if abs(dy) > .15 * screen_height:
            self.scroll[2] = True
            if now - self.scrolled > .15:
                self.scrolled = now; self.mouse(0x0800, data=-120 if dy > 0 else 120)

    def sync(self, controlling):
        if not controlling or self.app.paused: self.release()
        wanted = controlling and self.app.cfg["click_menu"]
        if wanted and not self.win: self.open()
        elif not wanted and self.win: self.win.destroy(); self.win, self.choice = None, "left"

    def open(self):
        self.win = w = tk.Toplevel(self.app.root)
        w.withdraw(); w.overrideredirect(True); w.attributes("-topmost", True)
        self.canvas = tk.Canvas(w, highlightthickness=0, cursor="hand2"); self.canvas.pack()
        self.draw(); no_focus(w); w.deiconify()

    def draw(self):
        if not self.win: return
        sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        keys = ["left", "right", "double", "drag", "scroll"]
        gap, bh, bw = max(sh // 60, 10), sh // 14, sh // 7
        width, height = bw + 2 * gap, len(keys) * (bh + gap) + gap
        self.win.geometry(f"{width}x{height}+{sw - width}+{sh // 100}")
        c = self.canvas; c.delete("all"); c.config(width=width, height=height, bg=o.BG)
        for i, key in enumerate(keys):
            y, on = gap + i * (bh + gap), key == self.choice
            c.create_rectangle(gap, y, gap + bw, y + bh, width=2, outline=o.LINE,
                               fill=o.TEXT if on else o.PANEL, tags=key)
            c.create_text(width / 2, y + bh / 2, text=NAMES[key].split()[0], fill=o.BG if on else o.TEXT,
                          font=("Segoe UI Semibold", -int(bh * .3)), tags=key)
            c.tag_bind(key, "<Button-1>", lambda e, k=key: self.pick(k))

    def pick(self, key):
        self.choice = key; self.draw()
