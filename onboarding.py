"""First-run experience: animated logo, welcome picture, local profile."""
import json, math, os, sys, time
import tkinter as tk
from tkinter import filedialog
from PIL import Image, ImageDraw, ImageOps, ImageTk
import profiles

def set_theme(dark):
    global BG, PANEL, LINE, TEXT, MUTED, ACCENT, IRIS, ERROR
    if dark:
        BG, PANEL, LINE, TEXT, MUTED, ERROR = "#000000", "#171717", "#333333", "#ffffff", "#9a9a9a", "#ff7b7b"
    else:
        BG, PANEL, LINE, TEXT, MUTED, ERROR = "#ffffff", "#f2f2f2", "#d9d9d9", "#000000", "#6e6e6e", "#c62828"
    ACCENT, IRIS = TEXT, MUTED

set_theme(False)
W, H, AA = 880, 620, 3          # design size, anti-aliasing factor
ASSETS = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "assets")

def rounded(img, radius):
    mask = Image.new("L", (img.width * AA, img.height * AA), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, mask.width - 1, mask.height - 1), radius * AA, fill=255)
    out = img.convert("RGBA"); out.putalpha(mask.resize(img.size, Image.LANCZOS))
    return out

def box(w, h, radius, fill):
    return rounded(Image.new("RGB", (w, h), fill), radius)

def logo(size, opening=1.0, look=0.0, ring=0.0):
    """The mark: an eye whose iris can look around, with a click ripple."""
    n = size * AA; c = n / 2
    img = Image.new("RGB", (n, n), BG); d = ImageDraw.Draw(img)
    half, lid = n * .42, n * .25 * max(opening, .03)
    xs = [-1 + i / 40 for i in range(81)]
    top = [(c + x * half, c - lid * (1 - x * x)) for x in xs]
    bottom = [(c + x * half, c + lid * (1 - x * x)) for x in reversed(xs)]
    shape = Image.new("L", (n, n), 0); ImageDraw.Draw(shape).polygon(top + bottom, fill=255)
    eye = Image.new("RGB", (n, n), PANEL); e = ImageDraw.Draw(eye)
    ix = c + look * n * .13
    for r, color in ((.19, ACCENT), (.12, IRIS), (.06, BG)):
        e.ellipse((ix - n*r, c - n*r, ix + n*r, c + n*r), fill=color)
    e.ellipse((ix + n*.025, c - n*.075, ix + n*.075, c - n*.025), fill=TEXT)
    img.paste(eye, (0, 0), shape)
    d.line(top + bottom + top[:2], fill=TEXT, width=max(int(n * .025), 1), joint="curve")
    if 0 < ring < 1:
        r = n * (.2 + .28 * ring)
        fade = Image.blend(Image.new("RGB", (1, 1), IRIS), Image.new("RGB", (1, 1), BG), ring).getpixel((0, 0))
        d.ellipse((c - r, c - r, c + r, c + r), outline=fade, width=int(n * .012) + 1)
    return img.resize((size, size), Image.LANCZOS)

def default_hero(w, h):
    """Stand-in artwork: a gaze path across a screen, ending in a click."""
    img = Image.new("RGB", (w * AA, h * AA), PANEL); d = ImageDraw.Draw(img)
    s = w * AA / 100
    for x in range(4, 100, 6):
        for y in range(4, int(h * AA / s), 6):
            d.ellipse((x*s - s*.25, y*s - s*.25, x*s + s*.25, y*s + s*.25), fill=LINE)
    hh = h * AA / s
    path = [(14 * s, hh*.7 * s), (32 * s, hh*.3 * s), (52 * s, hh*.62 * s), (74 * s, hh*.42 * s)]
    d.line(path, fill=ACCENT, width=int(s * .7), joint="curve")
    for i, (x, y) in enumerate(path):
        r = s * (1.2 + i * .5); d.ellipse((x - r, y - r, x + r, y + r), fill=IRIS)
    x, y = path[-1]
    for r in (6 * s, 9 * s):
        d.ellipse((x - r, y - r, x + r, y + r), outline=IRIS, width=int(s * .35))
    arrow = ((0, 0), (0, 13), (3.2, 10), (5.4, 15), (8, 14), (5.8, 9), (10, 9))
    d.polygon([(x + a * s, y + b * s) for a, b in arrow], fill=TEXT, outline=BG)
    return img.resize((w, h), Image.LANCZOS)

class Onboarding:
    def __init__(self, root, home, done, dark=False, adding=False):
        set_theme(dark)
        self.root, self.home, self.done = root, home, done
        self.profile = profiles.active(home)
        self.can_cancel = adding and self.profile is not None
        self.job = self.picked = None
        self.images = []
        fit = min(root.winfo_screenwidth() * .9 / W, root.winfo_screenheight() * .85 / H)
        self.s = min(root.winfo_fpixels("1i") / 96, fit)
        w, h = self.px(W), self.px(H)
        root.title("GazeCursor"); root.configure(bg=BG); root.resizable(False, False)
        root.geometry(f"{w}x{h}+{(root.winfo_screenwidth()-w)//2}+{max((root.winfo_screenheight()-h)//3, 0)}")
        self.canvas = tk.Canvas(root, width=w, height=h, bg=BG, highlightthickness=0)
        self.canvas.pack()
        import theme
        theme.chrome(root, dark)
        self.create_profile() if adding else self.splash()

    def px(self, v): return int(v * self.s)

    def font(self, size, bold=False):
        return ("Segoe UI Semibold" if bold else "Segoe UI", -self.px(size))

    def image(self, x, y, img, **kw):
        photo = ImageTk.PhotoImage(img); self.images.append(photo)
        return self.canvas.create_image(self.px(x), self.px(y), image=photo, **kw)

    def text(self, x, y, value, size, color=None, bold=False, **kw):
        return self.canvas.create_text(self.px(x), self.px(y), text=value, fill=color or TEXT,
                                       font=self.font(size, bold), **kw)

    def button(self, x, y, w, label, command, tag):
        self.image(x, y, box(self.px(w), self.px(52), self.px(14), ACCENT), anchor="nw", tags=tag)
        self.text(x + w / 2, y + 26, label, 17, BG, True, tags=tag)
        self.canvas.tag_bind(tag, "<Button-1>", lambda e: command())
        self.canvas.tag_bind(tag, "<Enter>", lambda e: self.canvas.config(cursor="hand2"))
        self.canvas.tag_bind(tag, "<Leave>", lambda e: self.canvas.config(cursor=""))

    def clear(self):
        if self.job: self.root.after_cancel(self.job); self.job = None
        self.canvas.delete("all"); self.canvas.config(cursor=""); self.images = []
        for key in ("<Return>", "<Escape>", "<space>", "<Button-1>"): self.root.unbind(key)

    # 1. animated logo
    def splash(self):
        start = time.monotonic()
        mark = self.canvas.create_image(self.px(W / 2), self.px(260))
        name = self.text(W / 2, 430, "GazeCursor", 44, BG, True)
        ease = lambda v: 1 - (1 - min(max(v, 0), 1)) ** 3
        def frame():
            t = time.monotonic() - start
            if t > 3.4: return self.after_splash()
            opening = ease(t / .7)
            if 2.1 < t < 2.4: opening = abs(t - 2.25) / .15       # one blink = one click
            look = math.sin((t - .7) * math.pi * 2 / 1.3) if .7 < t < 2.0 else 0
            self.photo = ImageTk.PhotoImage(logo(self.px(260), opening, look, (t - 2.4) / .7))
            self.canvas.itemconfig(mark, image=self.photo)
            k = ease((t - .9) / .8)
            mix = [int(int(BG[i:i+2], 16) * (1 - k) + int(TEXT[i:i+2], 16) * k) for i in (1, 3, 5)]
            self.canvas.itemconfig(name, fill="#%02x%02x%02x" % tuple(mix))
            self.job = self.root.after(16, frame)
        self.root.bind("<Button-1>", lambda e: self.after_splash())      # click to skip
        frame()

    def after_splash(self):
        if self.profile: self.finish()
        else: self.welcome()

    # 2. picture + Get started
    def hero(self, w, h):
        for name in ("hero.png", "hero.jpg"):
            try:
                with Image.open(os.path.join(ASSETS, name)) as im:
                    return ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), (w, h), Image.LANCZOS)
            except OSError:
                pass
        return default_hero(w, h)

    def welcome(self):
        self.clear()
        self.image(40, 40, rounded(self.hero(self.px(800), self.px(420)), self.px(28)), anchor="nw")
        self.text(40, 512, "Your eyes are the mouse.", 32, bold=True, anchor="w")
        self.text(40, 558, "Look to move. Blink to click.", 17, MUTED, anchor="w")
        self.button(640, 508, 200, "Get started", self.create_profile, "go")
        self.root.bind("<Return>", lambda e: self.create_profile())

    # 3. create user (stored only on this PC)
    def avatar(self):
        size = self.px(160)
        if self.picked: img = self.picked.resize((size, size), Image.LANCZOS)
        else:
            img = Image.new("RGB", (size, size), PANEL); d = ImageDraw.Draw(img)
            d.ellipse((size*.36, size*.22, size*.64, size*.5), fill=MUTED)
            d.ellipse((size*.2, size*.57, size*.8, size*1.2), fill=MUTED)
        return rounded(img, size // 2)

    def create_profile(self):
        self.clear()
        self.text(W / 2, 75, "Create your profile", 32, bold=True)
        self.text(W / 2, 115, "Saved only on this PC.", 16, MUTED)
        self.pic = self.image(W / 2, 235, self.avatar(), tags="pic")
        self.text(W / 2, 340, "Choose photo", 16, IRIS, True, tags="pic")
        self.canvas.tag_bind("pic", "<Button-1>", lambda e: self.choose())
        self.canvas.tag_bind("pic", "<Enter>", lambda e: self.canvas.config(cursor="hand2"))
        self.canvas.tag_bind("pic", "<Leave>", lambda e: self.canvas.config(cursor=""))
        self.text(260, 385, "Username", 15, MUTED, anchor="w")
        self.image(260, 402, box(self.px(360), self.px(52), self.px(14), PANEL), anchor="nw")
        self.entry = tk.Entry(self.canvas, font=self.font(18), bg=PANEL, fg=TEXT, insertbackground=TEXT,
                              relief="flat", highlightthickness=0, borderwidth=0)
        self.canvas.create_window(self.px(440), self.px(428), window=self.entry, width=self.px(330))
        self.entry.focus_set()
        self.error = self.text(W / 2, 473, "", 14, ERROR)
        self.button(260, 495, 360, "Create profile", self.submit, "save")
        self.text(W / 2, 575, "The photo is optional.", 13, MUTED)
        if self.can_cancel:
            self.text(60, 40, "Cancel", 16, MUTED, True, tags="cancel")
            self.canvas.tag_bind("cancel", "<Button-1>", lambda e: self.finish())
            self.root.bind("<Escape>", lambda e: self.finish())
        self.root.bind("<Return>", lambda e: self.submit())

    def choose(self):
        path = filedialog.askopenfilename(parent=self.root, title="Choose a photo",
                                          filetypes=[("Pictures", "*.png *.jpg *.jpeg *.bmp *.webp")])
        if not path: return
        try:
            with Image.open(path) as im:
                self.picked = ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), (256, 256), Image.LANCZOS)
        except Exception:
            return self.canvas.itemconfig(self.error, text="That file couldn't be opened. Try another picture.")
        photo = ImageTk.PhotoImage(self.avatar()); self.images.append(photo)
        self.canvas.itemconfig(self.pic, image=photo)
        self.canvas.itemconfig(self.error, text="")

    def submit(self):
        name = self.entry.get().strip()
        if not 2 <= len(name) <= 20:
            return self.canvas.itemconfig(self.error, text="Use 2 to 20 characters for your username.")
        if any(p["username"].lower() == name.lower() for p in profiles.load(self.home)["profiles"]):
            return self.canvas.itemconfig(self.error, text="That username is taken. Try another.")
        try:
            self.profile = profiles.add(self.home, name, self.picked)
        except OSError:
            return self.canvas.itemconfig(self.error, text="Couldn't save. Check free disk space and try again.")
        self.finish()

    def finish(self):
        self.clear(); self.canvas.destroy()
        self.root.geometry("")
        self.done(self.profile)
