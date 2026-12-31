"""Main window: navbar, calibration screen and controls."""
import math, os, time
import tkinter as tk
from tkinter import messagebox, ttk
from PIL import Image, ImageDraw, ImageTk
import onboarding as o
import profiles
import theme
from actions import NAMES

class UI:
    def __init__(self, app, home, profile):
        self.app, self.root, self.home, self.profile = app, app.root, home, profile
        self.s = self.root.winfo_fpixels("1i") / 96
        self.s = min(self.s, self.root.winfo_screenheight() * .85 / o.H)
        self.page = self.job = None
        self.view = "main"
        self.root.minsize(self.px(o.W), self.px(o.H))
        self.build()

    def px(self, v): return int(v * self.s)

    def photo(self, widget, img):
        widget.image = ImageTk.PhotoImage(img)
        return widget.image

    def style(self):
        st = ttk.Style(self.root); st.theme_use("clam")
        st.configure(".", background=o.BG, foreground=o.TEXT, font=("Segoe UI", 10), focuscolor=o.MUTED)
        st.configure("TButton", background=o.PANEL, bordercolor=o.LINE, lightcolor=o.PANEL,
                     darkcolor=o.PANEL, padding=10)
        st.map("TButton", background=[("active", o.LINE)])
        st.configure("Start.TButton", background=o.TEXT, foreground=o.BG, lightcolor=o.TEXT, darkcolor=o.TEXT,
                     bordercolor=o.TEXT, font=("Segoe UI Semibold", 16), padding=14)
        st.map("Start.TButton", background=[("active", o.MUTED)])
        st.configure("Horizontal.TScale", background=o.TEXT, troughcolor=o.PANEL, bordercolor=o.LINE,
                     lightcolor=o.TEXT, darkcolor=o.TEXT)
        st.configure("TCheckbutton", indicatorbackground=o.BG, indicatorforeground=o.TEXT)
        st.map("TCheckbutton", background=[("active", o.BG)])

    def hide(self):
        if self.job: self.root.after_cancel(self.job); self.job = None
        if self.page: self.page.destroy(); self.page = None

    def set_running(self, running):
        if not (self.page and self.calibrated and self.view == "main") or running == self.running: return
        self.running = running
        self.state.config(text="●  Running" if running else "●  Ready", fg="#22a06b" if running else o.MUTED)
        if running: self.live.pack(fill="x", before=self.camera_button)
        else: self.live.pack_forget()

    def build(self):
        o.set_theme(self.app.cfg["dark"]); self.style()
        if self.job: self.root.after_cancel(self.job); self.job = None
        if self.page: self.page.destroy()
        self.root.configure(bg=o.BG)
        self.page = tk.Frame(self.root, bg=o.BG); self.page.pack(fill="both", expand=True)
        theme.apply(self.root, self.app.cfg["dark"]); theme.chrome(self.root, self.app.cfg["dark"])
        self.navbar()
        tk.Frame(self.page, bg=o.LINE, height=1).pack(fill="x")
        body = tk.Frame(self.page, bg=o.BG); body.pack(fill="both", expand=True, padx=self.px(28), pady=self.px(16))
        self.calibrated = bool(self.app.cfg["model"])
        if self.view == "settings": self.settings(body)
        elif self.view == "gestures": self.gestures(body)
        else: (self.controls if self.calibrated else self.intro)(body)

    def navbar(self):
        bar = tk.Frame(self.page, bg=o.BG); bar.pack(fill="x", padx=self.px(20), pady=self.px(12))
        mark = tk.Label(bar, bg=o.BG, bd=0); mark.config(image=self.photo(mark, o.logo(self.px(40)))); mark.pack(side="left")
        tk.Label(bar, text="GazeCursor", bg=o.BG, fg=o.TEXT, font=("Segoe UI Semibold", 13)).pack(side="left", padx=self.px(8))
        # packed from the right: photo first, then the theme toggle to its left
        pic = tk.Label(bar, bg=o.BG, bd=0, cursor="hand2", takefocus=1, highlightthickness=2,
                       highlightbackground=o.BG, highlightcolor=o.MUTED)
        pic.config(image=self.photo(pic, self.avatar(self.profile, self.px(40)))); pic.pack(side="right")
        for key in ("<Button-1>", "<space>", "<Return>"): pic.bind(key, lambda e: self.menu(pic))
        w, h = self.px(52), self.px(28)
        sw = tk.Canvas(bar, width=w, height=h, bg=o.BG, highlightthickness=1, highlightbackground=o.BG,
                       highlightcolor=o.MUTED, cursor="hand2", takefocus=1)
        dark = self.app.cfg["dark"]
        track = o.box(w, h, h // 2, o.TEXT if dark else o.LINE)
        x = w - h if dark else 0
        ImageDraw.Draw(track).ellipse((x + 3, 3, x + h - 4, h - 4), fill=o.BG)
        sw.create_image(0, 0, anchor="nw", image=self.photo(sw, track))
        for key in ("<Button-1>", "<space>", "<Return>"): sw.bind(key, self.toggle_theme)
        sw.pack(side="right", padx=self.px(14))
        tk.Label(bar, text="Dark mode", bg=o.BG, fg=o.MUTED, font=("Segoe UI", 10)).pack(side="right")
        ttk.Button(bar, text="Settings" if self.view == "main" else "Back",
                   command=self.toggle_settings).pack(side="right", padx=self.px(16))

    def toggle_settings(self):
        self.view = "settings" if self.view == "main" else "main"; self.build()

    def show_gestures(self):
        self.view = "gestures"; self.build()

    def gestures(self, body):
        cfg = self.app.cfg
        st = ttk.Style(self.root)
        st.configure("TCombobox", fieldbackground=o.BG, background=o.PANEL, arrowcolor=o.TEXT, padding=8)
        st.map("TCombobox", fieldbackground=[("readonly", o.BG)], foreground=[("readonly", o.TEXT)],
               selectbackground=[("readonly", o.BG)], selectforeground=[("readonly", o.TEXT)])
        tk.Label(body, text="Clicks and gestures", bg=o.BG, fg=o.TEXT, font=("Segoe UI Semibold", 22)).pack(anchor="w")

        def row(label, key):
            tk.Label(body, text=label, bg=o.BG, fg=o.TEXT, font=("Segoe UI Semibold", 11)).pack(anchor="w", pady=(self.px(14), self.px(4)))
            names = [n for k, n in NAMES.items()]
            box = ttk.Combobox(body, values=names, state="readonly", width=28)
            box.set(NAMES[cfg[key]]); box.pack(anchor="w")

            def chosen(event):
                cfg[key] = next(k for k, n in NAMES.items() if n == box.get()); self.app.save()
            box.bind("<<ComboboxSelected>>", chosen)

        row("When I blink", "act_blink")
        row("When I close my eyes a bit longer (about 1 second)", "act_long")
        row("When I hold my gaze (turn on Dwell to click)", "act_dwell")
        menu = tk.BooleanVar(value=cfg["click_menu"])

        def show():
            cfg["click_menu"] = menu.get(); self.app.save()
        check = ttk.Checkbutton(body, text="Show the click menu while running", variable=menu, command=show)
        check.pack(anchor="w", pady=self.px(14)); check.on = menu
        tk.Label(body, text="Drag: gesture to pick up, again to drop. Scroll: look above or below the spot, "
                 "blink to stop.", bg=o.BG, fg=o.MUTED, font=("Segoe UI", 10)).pack(anchor="w")

    def settings(self, body):
        tk.Label(body, text="Settings", bg=o.BG, fg=o.TEXT, font=("Segoe UI Semibold", 22)).pack(anchor="w")
        ttk.Button(body, text="Clicks and gestures  →", command=self.show_gestures).place(relx=1, y=0, anchor="ne")
        on = tk.BooleanVar(value=self.app.cfg["filtering"])
        warning = tk.Frame(body, bg=o.PANEL, padx=self.px(18), pady=self.px(16),
                           highlightthickness=1, highlightbackground=o.ERROR)

        def apply(value):
            self.app.cfg["filtering"] = value; on.set(value); self.app.save(); warning.pack_forget()

        def clicked():
            if on.get(): return apply(True)
            on.set(True)                      # stays on until confirmed
            warning.pack(fill="x", pady=self.px(8), after=hint)

        check = ttk.Checkbutton(body, text="Cursor filtering (One Euro)", variable=on, command=clicked)
        check.pack(anchor="w", pady=(self.px(8), self.px(4)))
        check.on = on
        hint = tk.Label(body, text="Reduces shaking. The Smoothing slider works only while this is on.",
                        bg=o.BG, fg=o.MUTED, font=("Segoe UI", 10))
        hint.pack(anchor="w")
        sticky = tk.BooleanVar(value=self.app.cfg["magnetic"])

        def magnetic():
            self.app.cfg["magnetic"] = sticky.get(); self.app.save()

        box = ttk.Checkbutton(body, text="Magnetic cursor", variable=sticky, command=magnetic)
        box.pack(anchor="w", pady=(self.px(12), self.px(4))); box.on = sticky
        note = "Sticks to nearby buttons, links and icons so they are easier to click."
        if self.app.magnet.error: note = "Magnetic cursor couldn't start. Run run.bat again to install it."
        tk.Label(body, text=note, bg=o.BG, fg=o.MUTED, font=("Segoe UI", 10)).pack(anchor="w")
        tk.Label(warning, text="This will make the cursor jittery and movement less smooth.", bg=o.PANEL,
                 fg=o.TEXT, font=("Segoe UI Semibold", 11)).pack(anchor="w", pady=(0, self.px(12)))
        ttk.Button(warning, text="Disable anyway", command=lambda: apply(False)).pack(side="right")
        ttk.Button(warning, text="Cancel", command=lambda: apply(True)).pack(side="right", padx=self.px(8))

        typing = tk.BooleanVar(value=self.app.cfg["keyboard"])

        def keyboard():
            self.app.cfg["keyboard"] = typing.get(); self.app.save()

        key_box = ttk.Checkbutton(body, text="On-screen keyboard", variable=typing, command=keyboard)
        key_box.pack(anchor="w", pady=(self.px(12), self.px(4))); key_box.on = typing
        tk.Label(body, text="Large keys that open when you click into a text box.", bg=o.BG, fg=o.MUTED,
                 font=("Segoe UI", 10)).pack(anchor="w")
        self.head_setting(body)

    def head_setting(self, body):
        enabled = bool(self.app.profile.get("head"))
        var = tk.BooleanVar(value=enabled)
        card = tk.Frame(body, bg=o.PANEL, padx=self.px(18), pady=self.px(12),
                        highlightthickness=1, highlightbackground=o.ERROR)

        def cancel():
            var.set(enabled); card.pack_forget()

        def clicked():
            if var.get() == enabled: return cancel()
            for w in card.winfo_children(): w.destroy()
            title = ("Your head movement will now move the cursor." if var.get()
                     else "Your head movement will no longer be calibrated.")
            tk.Label(card, text=title, bg=o.PANEL, fg=o.TEXT, font=("Segoe UI Semibold", 11)).pack(anchor="w")
            tk.Label(card, text="Recalibration required: your current calibration will be removed.",
                     bg=o.PANEL, fg=o.TEXT, font=("Segoe UI", 10)).pack(anchor="w", pady=self.px(6))
            value = var.get()
            ttk.Button(card, text="Enable and recalibrate" if value else "Disable and recalibrate",
                       command=lambda: self.app.set_head(value)).pack(side="right")
            ttk.Button(card, text="Cancel", command=cancel).pack(side="right", padx=self.px(8))
            card.pack(fill="x", pady=self.px(8))

        box = ttk.Checkbutton(body, text="Include head movement", variable=var, command=clicked)
        box.pack(anchor="w", pady=(self.px(12), self.px(4))); box.on = var
        tk.Label(body, text="Turn your head along with your eyes to steer. Requires recalibration.",
                 bg=o.BG, fg=o.MUTED, font=("Segoe UI", 10)).pack(anchor="w")

    def menu(self, anchor):
        m = tk.Menu(self.root, tearoff=0, bg=o.BG, fg=o.TEXT, activebackground=o.PANEL,
                    activeforeground=o.TEXT, font=("Segoe UI", 11))
        m.add_command(label=self.profile["username"], state="disabled")
        m.add_command(label="New profile", command=self.app.new_profile)
        m.add_command(label="Delete profile", command=self.delete)
        others = [p for p in profiles.load(self.home)["profiles"] if p["id"] != self.profile["id"]]
        if others: m.add_separator()
        m.images = []
        for p in others:
            m.images.append(ImageTk.PhotoImage(self.avatar(p, self.px(28))))
            m.add_command(label="  " + p["username"], image=m.images[-1], compound="left",
                          command=lambda p=p: self.app.switch(p))
        self.popup = m
        m.tk_popup(anchor.winfo_rootx(), anchor.winfo_rooty() + anchor.winfo_height())

    def delete(self):
        if messagebox.askyesno("Delete profile", f"Delete {self.profile['username']}? This also removes "
                               "their photo and calibration.", icon="warning", default="no", parent=self.root):
            self.app.delete_profile()

    def avatar(self, profile, size):
        if profile.get("avatar"):
            try:
                with Image.open(os.path.join(self.home, profile["avatar"])) as im:
                    return o.rounded(im.resize((size, size), Image.LANCZOS), size // 2)
            except OSError:
                pass
        img = Image.new("RGB", (size, size), o.LINE)
        d = ImageDraw.Draw(img)
        d.ellipse((size*.34, size*.2, size*.66, size*.52), fill=o.MUTED)
        d.ellipse((size*.18, size*.58, size*.82, size*1.2), fill=o.MUTED)
        return o.rounded(img, size // 2)

    def toggle_theme(self, event=None):
        self.app.cfg["dark"] = not self.app.cfg["dark"]; self.app.save(); self.build()

    def status(self, body):
        tk.Label(body, textvariable=self.app.status, bg=o.BG, fg=o.MUTED, wraplength=self.px(700),
                 font=("Segoe UI", 10)).pack(side="bottom")

    def intro(self, body):
        tk.Label(body, text="First, let's calibrate", bg=o.BG, fg=o.TEXT, font=("Segoe UI Semibold", 22)).pack()
        c = tk.Canvas(body, width=self.px(420), height=self.px(270), bg=o.BG, highlightthickness=0); c.pack()
        ttk.Button(body, text="Start calibration", command=self.app.begin_calibration).pack(pady=self.px(6))
        tk.Label(body, text="Calibration helps us understand your eye measurements.", bg=o.BG, fg=o.MUTED,
                 font=("Segoe UI", 10)).pack(side="bottom", anchor="e")
        self.status(body)
        self.animate(c)

    def animate(self, c):
        """A target hops around a screen while the eye follows it."""
        p = self.px
        c.create_rectangle(p(60), p(8), p(360), p(170), outline=o.TEXT, width=p(2))
        spots = [(90, 36), (210, 36), (330, 36), (330, 142), (210, 89), (90, 142)]
        for x, y in spots: c.create_oval(p(x-3), p(y-3), p(x+3), p(y+3), fill=o.LINE, outline="")
        line = c.create_line(0, 0, 0, 0, fill=o.MUTED, dash=(3, 5))
        ring = c.create_oval(0, 0, 0, 0, outline=o.TEXT, width=p(2))
        dot = c.create_oval(0, 0, 0, 0, fill=o.TEXT, outline="")
        eye = c.create_image(p(210), p(222))
        start = time.monotonic()
        def frame():
            t = (time.monotonic() - start) / 1.1
            i, k = int(t) % len(spots), min((t % 1) / .45, 1)
            k = k * k * (3 - 2 * k)
            (ax, ay), (bx, by) = spots[i - 1], spots[i]
            x, y = ax + (bx - ax) * k, ay + (by - ay) * k
            r = 10 + 5 * math.sin(t * math.pi * 4)
            c.coords(ring, p(x-r), p(y-r), p(x+r), p(y+r)); c.coords(dot, p(x-5), p(y-5), p(x+5), p(y+5))
            c.coords(line, p(210), p(200), p(x), p(y))
            c.itemconfig(eye, image=self.photo(c, o.logo(p(100), look=(x - 210) / 120)))
            self.job = self.root.after(30, frame)
        frame()

    def controls(self, body):
        a = self.app
        self.status(body)
        left = tk.Frame(body, bg=o.BG); left.pack(side="left", fill="both", expand=True, padx=(0, self.px(20)))
        right = tk.Frame(body, bg=o.BG); right.pack(side="left", fill="both", expand=True)

        def card(parent, title):
            frame = tk.Frame(parent, bg=o.BG, padx=self.px(16), pady=self.px(8),
                             highlightthickness=1, highlightbackground=o.LINE)
            frame.pack(fill="x", pady=(0, self.px(10)))
            tk.Label(frame, text=title, bg=o.BG, fg=o.TEXT, font=("Segoe UI Semibold", 11)).pack(anchor="w")
            return frame
        self.state = tk.Label(left, text="●  Ready", bg=o.BG, fg=o.MUTED, font=("Segoe UI Semibold", 10))
        self.state.pack(anchor="w", pady=(0, self.px(8)))
        ttk.Button(left, textvariable=a.start_text, style="Start.TButton",
                   command=a.start_stop).pack(fill="x", pady=(0, self.px(12)))
        # shown only while the mouse is running (see set_running)
        self.live = tk.Frame(left, bg=o.BG)
        ttk.Button(self.live, text="Recenter", command=a.recenter).pack(fill="x", pady=self.px(4))
        tip = tk.Frame(self.live, bg=o.BG, padx=self.px(16), pady=self.px(14),
                        highlightthickness=1, highlightbackground=o.LINE)
        tip.pack(fill="x", pady=self.px(8))
        tk.Label(tip, text="Improve your cursor movement!", bg=o.BG, fg=o.TEXT,
                 font=("Segoe UI Semibold", 11)).pack(anchor="w", pady=(0, self.px(8)))
        ttk.Button(tip, text="Recalibrate", command=a.begin_calibration).pack(fill="x")
        self.camera_button = ttk.Button(left, text="Start / stop camera", command=a.toggle_camera)
        self.camera_button.pack(fill="x", pady=self.px(4))
        self.running = False
        keys = card(left, "Shortcuts")
        keys.pack_configure(pady=(self.px(8), 0))
        for combo, what in (("Ctrl+Alt+P", "Pause"), ("Ctrl+Alt+R", "Recenter"), ("Ctrl+Alt+Q", "Stop"),
                            ("Eyes closed 2 s", "Pause or resume")):
            line = tk.Frame(keys, bg=o.BG); line.pack(fill="x", pady=self.px(2))
            tk.Label(line, text=what, bg=o.BG, fg=o.MUTED, font=("Segoe UI", 10)).pack(side="left")
            tk.Label(line, text=combo, bg=o.PANEL, fg=o.TEXT, font=("Segoe UI", 9), padx=6).pack(side="right")
        cursor, clicking, camera = card(right, "Cursor"), card(right, "Clicking"), card(right, "Camera")
        a.slider(cursor, "Sensitivity", "sensitivity", .5, 1.5)
        a.slider(cursor, "Smoothing", "smoothing", 0, 1)
        a.check(clicking, "Blink to click", "blink")
        a.slider(clicking, "Blink length (ms)", "blink_ms", 120, 600)
        a.check(clicking, "Dwell to click", "dwell")
        a.slider(clicking, "Dwell time (ms)", "dwell_ms", 600, 2500)
        a.slider(camera, "Device number", "camera", 0, 3)
