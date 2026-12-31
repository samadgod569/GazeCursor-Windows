"""GazeCursor for Windows: your eyes move the real mouse, a deliberate blink clicks."""
import ctypes, json, math, os, threading, time, urllib.request
import tkinter as tk
from collections import deque
from tkinter import ttk
import numpy as np
from onboarding import Onboarding
from ui import UI
import profiles
import theme
from magnet import Magnet
from keyboard import Keyboard
from actions import Actions

HOME = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "GazeCursor")
MODEL = os.path.join(HOME, "face_landmarker.task")
CONFIG = os.path.join(HOME, "config.json")
MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/face_landmarker/"
             "face_landmarker/float16/1/face_landmarker.task")
DEFAULTS = dict(camera=0, sensitivity=1.0, smoothing=0.7, blink=True, blink_ms=220,
                dwell=False, dwell_ms=1200, model=None, dark=False, filtering=True, magnetic=False, keyboard=True,
                click_menu=True, act_blink="menu", act_long="none", act_dwell="menu")
GRID = [(x, y) for row, y in enumerate((.15, .383, .617, .85))
        for x in (.12, .373, .627, .88)[::1 if row % 2 == 0 else -1]]
CLOSED = 0.13

# ---------- gaze math (ported from the Android app) ----------
def features(lm, w, h):
    """Returns ([left u, v, r, right u, v, r, yaw, pitch], openness, usable)."""
    p = lambda i: np.array((lm[i].x * w, lm[i].y * h))
    eyes = []
    for left, right, up, low, iris in ((33, 133, 159, 145, 468), (362, 263, 386, 374, 473)):
        axis = p(right) - p(left)
        width = math.hypot(*axis)
        if width < 6: return None, 1.0, False
        ax = axis / width
        normal = np.array((-ax[1], ax[0]))
        c = (p(left) + p(right)) / 2
        d = p(iris) - c
        top = (p(up) - c) @ normal
        opening = (p(low) - c) @ normal - top
        if opening <= 1e-3: return None, 0.0, False
        eyes.append((d @ ax / width, d @ normal / width, (d @ normal - top) / opening, opening / width))
    openness = np.mean(eyes, axis=0)[3]
    face_w = abs(p(454)[0] - p(234)[0]); face_h = abs(p(152)[1] - p(10)[1])
    if face_w < 1 or face_h < 1: return None, openness, False
    yaw = (p(1)[0] - (p(454)[0] + p(234)[0]) / 2) / face_w
    pitch = (p(1)[1] - (p(152)[1] + p(10)[1]) / 2) / face_h
    usable = openness >= CLOSED and abs(yaw) <= .35 and face_w / w >= .15
    return np.array((*eyes[0][:3], *eyes[1][:3], yaw, pitch)), openness, usable

MODELS = ([0, 1, 2, 7, 8], [0, 1, 2, 4, 5, 6, 7, 8], list(range(9)))

def phi(z):
    u, v, r, yaw, pitch = z.T
    return np.stack((np.ones_like(u), u, v, r, u * v, u * u, v * v, yaw, pitch), axis=1)

def fit(X, Y, lam, cols, weights):
    mean = X.mean(0)
    std = np.maximum(X.std(0), (.01, .01, .03, .02, .02))
    A = phi(np.clip((X - mean) / std, -5, 5))[:, cols]
    ridge = lam * weights.sum() * np.eye(len(cols)); ridge[0, 0] = 0
    W = np.zeros((9, 2))
    W[cols] = np.linalg.solve(A.T @ (A * weights[:, None]) + ridge, A.T @ (Y * weights[:, None]))
    return dict(mean=mean.tolist(), std=std.tolist(), w=W.tolist())

def predict(m, X):
    z = np.clip((np.atleast_2d(X) - m["mean"]) / m["std"], -5, 5)
    return np.clip(phi(z) @ np.array(m["w"]), -.25, 1.25)

def fit_robust(X, Y, ids, size):
    """Pick model by leave-one-dot-out error, down-weight bad dots. Returns (model, {dot: px})."""
    best = None
    for cols in MODELS:
        for lam in (.02, .1, .4):
            err, held = {}, np.zeros_like(Y, dtype=float)
            for t in np.unique(ids):
                tr = ids != t
                m = fit(X[tr], Y[tr], lam, cols, np.ones(tr.sum()))
                held[~tr] = predict(m, X[~tr])
                err[t] = np.linalg.norm((held[~tr] - Y[~tr]) * size, axis=1).mean()
            score = np.mean(sorted(err.values())[:-1])
            if best is None or score < best[0]: best = (score, lam, cols, err, held)
    _, lam, cols, err, held = best
    scale = max(np.median(list(err.values())), .08 * size[0])
    w = np.array([min(1.0, max((2 * scale / max(err[t], 1)) ** 2, .05)) for t in ids])
    return fit(X, Y, lam, cols, w), err, held

def view(F, eye):
    """5 inputs for the mapping: eye 0 = left, 1 = right, None = both averaged."""
    F = np.atleast_2d(F)
    e = (F[:, :3] + F[:, 3:6]) / 2 if eye is None else F[:, 3*eye:3*eye+3]
    return np.hstack((e, F[:, 6:8]))

def fit_eyes(F, Y, ids, size):
    """Try every way of using the eyes. Returns (model, {dot: px}, {method: px})."""
    one = {e: fit_robust(view(F, e), Y, ids, size) for e in (None, 0, 1)}
    px = lambda p: np.linalg.norm((p - Y) * size, axis=1)
    mean = lambda p: np.mean([px(p)[ids == t].mean() for t in np.unique(ids)])
    w = np.array([1 / max(mean(one[e][2]), 1) ** 2 for e in (0, 1)]); w /= w.sum()
    options = {"both averaged": ([(None, 1.0)], one[None][2]),
               "each eye separate": ([(0, w[0]), (1, w[1])], w[0] * one[0][2] + w[1] * one[1][2]),
               "left eye only": ([(0, 1.0)], one[0][2]),
               "right eye only": ([(1, 1.0)], one[1][2])}
    scores = {k: mean(v[1]) for k, v in options.items()}
    name = min(scores, key=scores.get)
    if scores[name] > .95 * scores["both averaged"]: name = "both averaged"   # switch only if clearly better
    parts, held = options[name]
    model = dict(mode=name, parts=[[e, float(k), one[e][0]] for e, k in parts])
    return model, {t: px(held)[ids == t].mean() for t in np.unique(ids)}, scores

class OneEuro:
    """One Euro Filter (Casiez et al., 2012) on a 2D point: heavy smoothing while your
    gaze is still, light smoothing while it moves."""
    BETA, D_CUTOFF = 3.0, 1.0      # higher BETA = less lag, more jitter

    def __init__(self): self.x = None

    def __call__(self, raw, t, smoothing):
        raw = np.asarray(raw, float)
        if self.x is None:
            self.x, self.raw, self.dx, self.t = raw, raw, np.zeros(2), t
            return self.x
        dt = max(t - self.t, 1e-3); self.t = t
        alpha = lambda cut: 1 / (1 + 1 / (2 * math.pi * cut * dt))
        # speed comes from raw samples; measuring from the lagging output overstates it
        self.dx = self.dx + alpha(self.D_CUTOFF) * ((raw - self.raw) / dt - self.dx)
        self.raw = raw
        min_cutoff = 1.5 - 1.3 * smoothing
        self.x = self.x + alpha(min_cutoff + self.BETA * math.hypot(*self.dx)) * (raw - self.x)
        return self.x

# ---------- camera + face tracking thread ----------
class Tracker(threading.Thread):
    def __init__(self, camera):
        super().__init__(daemon=True)
        self.camera, self.latest, self.error, self.ready = camera, None, None, False
        self.stop = threading.Event()

    def run(self):
        cap = None
        try:
            import cv2, mediapipe as mp
            from mediapipe.tasks.python import BaseOptions, vision
            if not os.path.exists(MODEL):
                urllib.request.urlretrieve(MODEL_URL, MODEL + ".part")
                os.replace(MODEL + ".part", MODEL)
            with open(MODEL, "rb") as f: data = f.read()
            marker = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
                base_options=BaseOptions(model_asset_buffer=data),
                running_mode=vision.RunningMode.VIDEO))
            cap = cv2.VideoCapture(self.camera, cv2.CAP_DSHOW)
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640); cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            last = 0
            while not self.stop.is_set():
                ok, frame = cap.read()
                if not ok: raise RuntimeError("Camera not available. Try another camera number.")
                last = max(last + 1, int(time.monotonic() * 1000))
                image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                faces = marker.detect_for_video(image, last).face_landmarks
                h, w = frame.shape[:2]
                self.latest = features(faces[0], w, h) if faces else (None, 1.0, False)
                self.ready = True
        except Exception as e:
            self.error = str(e)
        finally:
            if cap: cap.release()

# ---------- app ----------
class App:
    def __init__(self, root, profile):
        self.root, self.u32 = root, ctypes.windll.user32
        self.cfg = dict(DEFAULTS)
        try:
            with open(CONFIG) as f: self.cfg.update(json.load(f))
        except (OSError, ValueError): pass
        self.profile = profile
        self.magnet = Magnet()
        self.keyboard = Keyboard(root)
        self.actions = Actions(self)
        self.cfg["model"] = profile.get("model", self.cfg["model"])   # calibration belongs to the person
        self.tracker = self.overlay = self.cal = None
        self.controlling = self.paused = False
        self.drift = np.zeros(2); self.keys = set()
        self.reset_motion()
        root.title("GazeCursor"); root.resizable(False, False)
        self.want_calibration = self.want_control = self.resume = False
        self.start_text = tk.StringVar(value="Start")
        self.status = tk.StringVar(value="")
        self.ui = UI(self, HOME, profile)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.tick()

    def slider(self, box, text, key, lo, hi):
        whole = isinstance(DEFAULTS[key], int)
        row = ttk.Frame(box); row.pack(fill="x", pady=(8, 2))
        ttk.Label(row, text=text).pack(side="left")
        label = ttk.Label(row, foreground="#8a8a8a"); label.pack(side="right")
        def change(value):
            self.cfg[key] = int(float(value)) if whole else round(float(value), 2)
            label.config(text=str(self.cfg[key]))
        ttk.Scale(box, from_=lo, to=hi, value=self.cfg[key], command=change).pack(fill="x")
        change(self.cfg[key])

    def check(self, box, text, key):
        var = tk.BooleanVar(value=self.cfg[key])
        ttk.Checkbutton(box, text=text, variable=var,
                        command=lambda: self.cfg.update({key: var.get()})).pack(anchor="w", pady=(8, 0))

    def save(self):
        with open(CONFIG, "w") as f: json.dump(self.cfg, f)
        self.profile["model"] = self.cfg["model"]
        profiles.update(HOME, self.profile)

    def switch(self, profile):
        self.stop_camera(""); self.save()
        profiles.select(HOME, profile["id"]); self.use(profile)

    def use(self, profile):
        self.profile = self.ui.profile = profile
        self.cfg["model"] = profile.get("model"); self.drift[:] = 0
        self.ui.view = "main"; self.ui.build()

    def new_profile(self):
        self.stop_camera(""); self.save(); self.add_screen()

    def delete_profile(self):
        self.stop_camera(""); profiles.delete(HOME, self.profile)
        remaining = profiles.active(HOME)
        if remaining: self.use(remaining)
        else: self.add_screen()

    def set_head(self, on):
        """Head movement changes what calibration means, so the old one is removed."""
        self.stop_camera("Calibration removed. Please calibrate again.")
        self.profile["head"] = on
        self.cfg["model"] = None; self.drift[:] = 0; self.save()
        self.ui.view = "main"; self.ui.build()

    def add_screen(self):
        self.ui.hide()
        def done(profile):
            self.root.protocol("WM_DELETE_WINDOW", self.close)
            self.use(profile)
        # closing the window here must not write a deleted profile back
        self.root.protocol("WM_DELETE_WINDOW", self.root.destroy)
        Onboarding(self.root, HOME, done, self.cfg["dark"], adding=True)

    def screen(self):
        return np.array((self.u32.GetSystemMetrics(0), self.u32.GetSystemMetrics(1)), float)

    def reset_motion(self):
        self.recent, self.history = deque(maxlen=3), deque(maxlen=90)
        self.filter = OneEuro()
        self.closed_at = self.dwell_at = self.anchor = self.centering = None
        self.set_to, self.yield_until, self.toggled = None, 0, False
        self.opens, self.last_open = deque(maxlen=150), deque(maxlen=5)
        self.squint_at, self.hold_until = None, 0

    def start_stop(self):
        if self.controlling or self.want_control: return self.stop_camera("Stopped.")
        if self.overlay: return
        if self.tracker and self.tracker.ready: return self.toggle_control()
        self.want_control = True
        if not self.tracker: self.toggle_camera()

    def begin_calibration(self):
        self.want_control, self.resume = False, self.controlling
        if self.tracker and self.tracker.ready: return self.calibrate()
        self.want_calibration = True
        if not self.tracker: self.toggle_camera()

    def toggle_camera(self):
        if self.tracker: return self.stop_camera("Camera stopped.")
        self.tracker = Tracker(self.cfg["camera"]); self.tracker.start()
        self.status.set("Starting camera… (first run downloads the face model)")

    def stop_camera(self, message):
        self.want_calibration = self.want_control = False
        if self.tracker: self.tracker.stop.set()
        self.tracker, self.controlling = None, False
        self.close_overlay(); self.status.set(message)

    def toggle_control(self):
        if not (self.tracker and self.tracker.ready and self.cfg["model"]):
            return self.status.set("Start the camera and calibrate first.")
        self.controlling, self.paused = not self.controlling, False
        self.reset_motion()
        self.status.set("Your eyes now control the mouse." if self.controlling else "Mouse control off.")

    def open_overlay(self):
        self.overlay = tk.Toplevel(self.root); self.overlay.attributes("-fullscreen", True, "-topmost", True)
        self.canvas = tk.Canvas(self.overlay, bg="#000000", highlightthickness=0); self.canvas.pack(fill="both", expand=True)
        self.overlay.bind("<Escape>", lambda e: self.close_overlay()); self.overlay.focus_force()

    def close_overlay(self):
        if self.overlay: self.overlay.destroy()
        self.overlay = self.cal = self.centering = None

    def dot(self, x, y, text):
        w, h = self.screen(); self.canvas.delete("all")
        self.canvas.create_oval(x*w-18, y*h-18, x*w+18, y*h+18, outline="white", width=3)
        self.canvas.create_oval(x*w-6, y*h-6, x*w+6, y*h+6, fill="white", outline="")
        self.canvas.create_text(w/2, h*.5 if y != .5 else h*.6, text=text, fill="white", font=("Segoe UI", 16))

    def calibrate(self):
        if not (self.tracker and self.tracker.ready): return self.status.set("Start the camera first.")
        self.close_overlay(); self.controlling = False; self.open_overlay()
        self.cal = dict(queue=list(range(16)), i=0, data={}, got=[], at=time.monotonic(), redone=False)

    def calibration_step(self, f, usable, now):
        c = self.cal; t = c["queue"][c["i"]]
        self.dot(*GRID[t], f"{'Turn your head and eyes to' if self.profile.get('head') else 'Look at'} the dot  "
                 f"{c['i']+1}/{len(c['queue'])}   (Esc cancels)")
        if now - c["at"] < (1.8 if self.profile.get("head") else 1.2): return   # heads move slower
        if usable: c["got"].append(f)
        if len(c["got"]) < 30:
            if now - c["at"] > 12:
                self.close_overlay(); self.status.set("Calibration failed: face the camera in better light.")
            return
        got = np.array(c["got"])
        mad = np.maximum(np.median(abs(got - np.median(got, 0)), 0) * 1.48, .004)
        c["data"][t] = got[(abs(got - np.median(got, 0))[:, [0, 1, 3, 4]] <= 3.5 * mad[[0, 1, 3, 4]]).all(1)]
        c.update(i=c["i"] + 1, got=[], at=now)
        if c["i"] < len(c["queue"]): return
        X = np.vstack(list(c["data"].values()))
        ids = np.concatenate([[k] * len(v) for k, v in c["data"].items()])
        model, err, scores = fit_eyes(X, np.array([GRID[k] for k in ids]), ids, self.screen())
        limit = max(2.5 * np.median(list(err.values())), .15 * self.screen()[0])
        bad = sorted((k for k in err if err[k] > limit), key=err.get)[-2:]
        if bad and not c["redone"]:
            c["redone"] = True; c["queue"] += [int(k) for k in bad]; return
        self.cfg["model"] = model; self.drift[:] = 0; self.save(); self.close_overlay()
        if not self.ui.calibrated: self.ui.build()
        if self.resume:
            self.resume = False; self.toggle_control()
        self.status.set(f"Calibrated using {model['mode']}. Errors: "
                        + ", ".join(f"{k} {v:.0f} px" for k, v in scores.items()))

    def recenter(self):
        if not (self.tracker and self.tracker.ready and self.cfg["model"]):
            return self.status.set("Start the camera and calibrate first.")
        if self.overlay: return
        self.open_overlay(); self.dot(.5, .5, "Look at the center dot")
        self.centering = (time.monotonic(), [])

    def gaze(self, f):
        m = self.cfg["model"]
        parts = m.get("parts", [[None, 1.0, m]])          # old calibrations still work
        p = sum(k * predict(sub, view(f, e))[0] for e, k, sub in parts)
        return .5 + (p - .5) * self.cfg["sensitivity"] + self.drift

    def click(self):
        self.u32.mouse_event(2, 0, 0, 0, 0); self.u32.mouse_event(4, 0, 0, 0, 0)

    def control_step(self, f, openness, usable, now):
        # thresholds follow YOUR normal eye opening, not a fixed number
        base = np.percentile(self.opens, 70) if len(self.opens) >= 10 else .28
        shut = max(.08, .55 * base)
        dropping = openness < .75 * base or (
            len(self.last_open) == 5 and openness < .84 * np.median(self.last_open))
        self.last_open.append(openness)
        if openness >= shut: self.opens.append(openness)
        if openness < shut:                         # eyes closed: freeze, time the blink
            if not self.closed_at:
                self.closed_at = now
                if not self.squint_at or now - self.squint_at > .5: self.squint_at = now
            if now - self.closed_at >= 2 and not self.toggled:
                self.paused, self.toggled = not self.paused, True
                ctypes.windll.kernel32.Beep(500 if self.paused else 900, 200)
            self.dwell_at = None
            return
        if self.closed_at:
            if openness < .7 * base: return          # still opening
            length = (now - self.closed_at) * 1000; start = self.squint_at
            self.closed_at, self.squint_at, self.toggled = None, None, False
            self.hold_until = now + .35; self.recent.clear(); self.last_open.clear()
            if self.cfg["blink"] and not self.paused and self.cfg["blink_ms"] <= length <= 1800:
                long_at = max(700, self.cfg["blink_ms"] + 200)
                kind = "long" if length >= long_at and self.cfg["act_long"] != "none" else "blink"
                if kind == "blink" and length > 1200: return
                before = [p for t, p in self.history if t <= start - .15]
                if before:                           # click where you looked BEFORE blinking
                    self.u32.SetCursorPos(*before[-1]); self.set_to = before[-1]
                    if self.actions.gesture(kind, *before[-1]): ctypes.windll.kernel32.Beep(1200, 40)
            return
        if dropping:                                 # eyelids moving: don't chase them
            self.squint_at = self.squint_at or now
            if now - self.squint_at < .5: return
        else:
            self.squint_at = None
        if now < self.hold_until: return
        if self.paused or not usable: self.dwell_at = None; return
        pt = POINT(); self.u32.GetCursorPos(ctypes.byref(pt))
        if self.set_to and math.hypot(pt.x - self.set_to[0], pt.y - self.set_to[1]) > 8:
            self.yield_until = now + 1.5            # you touched the real mouse: let it win
        self.set_to = (pt.x, pt.y)
        if now < self.yield_until: self.dwell_at = None; return
        self.recent.append(f)
        size = self.screen()
        on = self.cfg["filtering"]        # off: newest frame only, no filter, no dead zone
        p = np.clip(self.gaze(np.median(self.recent, axis=0) if on else f), 0, 1) * size
        s = self.cfg["smoothing"]
        x, y = self.filter(p / size[1], now, s) * size[1] if on else p
        if not on: self.filter = OneEuro()    # start fresh when turned back on
        scroll = self.actions.scroll
        if scroll:                                   # cursor stays put while you scroll
            self.actions.step_scroll(y, size[1], now)
            self.history.append((now, self.set_to))
            back = scroll[2] and math.dist(scroll[:2], (x, y)) < .08 * size[1]
            if not (back and self.cfg["dwell"]): self.dwell_at = None
            elif not self.dwell_at: self.dwell_at = now
            elif now - self.dwell_at >= self.cfg["dwell_ms"] / 1000:
                self.actions.scroll = self.dwell_at = self.anchor = None
            return
        if self.cfg["magnetic"]:
            x, y = self.magnet.apply(x, y, size[1])
        if math.hypot(x - pt.x, y - pt.y) > (1 + 3 * s if on else 0):
            self.u32.SetCursorPos(int(x), int(y))
            self.u32.GetCursorPos(ctypes.byref(pt)); self.set_to = (pt.x, pt.y)
        self.history.append((now, self.set_to))
        if not self.cfg["dwell"]: return
        if self.anchor is None or math.dist(self.anchor, (x, y)) > 45:
            self.anchor, self.dwell_at = (x, y), now
        elif self.dwell_at and now - self.dwell_at >= self.cfg["dwell_ms"] / 1000:
            self.actions.gesture("dwell", *self.set_to); self.dwell_at = None      # re-arms only after you look away

    def hotkeys(self):
        down = lambda k: self.u32.GetAsyncKeyState(k) & 0x8000
        now = {k for k in "PRQ" if down(0x11) and down(0x12) and down(ord(k))}
        for k in now - self.keys:
            if k == "P": self.paused = not self.paused
            if k == "R": self.recenter()
            if k == "Q": self.controlling = False; self.close_overlay(); self.status.set("Mouse control off.")
        self.keys = now

    def tick(self):
        self.hotkeys()
        t = self.tracker
        if t and t.error: self.stop_camera("Error: " + t.error)
        elif t and t.latest is not None:
            (f, openness, usable), t.latest = t.latest, None
            now = time.monotonic()
            if self.status.get().startswith("Starting"): self.status.set("Camera ready.")
            if self.want_control:
                self.want_control = False; self.toggle_control()
            elif self.want_calibration:
                self.want_calibration = False; self.calibrate()
            elif self.cal: self.calibration_step(f, usable, now)
            elif self.centering:
                start, got = self.centering
                if usable and now - start > 1: got.append(self.gaze(f))
                if len(got) >= 20:
                    self.drift = np.clip(self.drift + .5 - np.median(got, 0), -.15, .15); self.close_overlay()
                elif now - start > 6: self.close_overlay()
            elif self.controlling: self.control_step(f, openness, usable, now)
        self.start_text.set("Stop" if self.controlling or self.want_control else "Start")
        self.ui.set_running(self.controlling)
        self.actions.sync(self.controlling)
        self.keyboard.sync(self.controlling and self.cfg["keyboard"])
        self.root.after(10, self.tick)

    def close(self):
        self.save(); self.stop_camera(""); self.root.destroy()

class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

if __name__ == "__main__":
    os.makedirs(HOME, exist_ok=True)
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    root = tk.Tk()
    theme.icon(root)
    try:
        with open(CONFIG) as f: dark = bool(json.load(f).get("dark"))
    except (OSError, ValueError, AttributeError):
        dark = False
    Onboarding(root, HOME, lambda profile: App(root, profile), dark)
    root.mainloop()
