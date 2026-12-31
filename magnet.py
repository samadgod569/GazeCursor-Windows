"""Magnetic cursor: pull the pointer onto a nearby clickable item (Windows UI Automation).
Looking things up can be slow, so it runs on its own thread."""
import math, threading, time

CLICKABLE = {n + "Control" for n in ("Button", "SplitButton", "Hyperlink", "ListItem", "MenuItem", "TabItem",
                                     "TreeItem", "CheckBox", "RadioButton", "ComboBox", "Edit")}

def distance(x, y, r):
    """Pixels from a point to a rectangle (left, top, right, bottom); 0 inside."""
    return math.hypot(max(r[0] - x, 0, x - r[2]), max(r[1] - y, 0, y - r[3]))

class Magnet:
    def __init__(self):
        self.point = self.rect = None
        self.asked = self.found = 0
        self.scale, self.thread, self.error = 1.0, None, None

    def apply(self, x, y, screen_height):
        """Takes where you are looking, returns where the cursor should go."""
        now = time.monotonic()
        self.point, self.asked, self.scale = (int(x), int(y)), now, screen_height / 1080
        if not self.thread:
            self.thread = threading.Thread(target=self.run, daemon=True); self.thread.start()
        r = self.rect
        # let go once you look clearly away, or if the information is old
        if not r or now - self.found > 1 or distance(x, y, r) > 80 * self.scale:
            return x, y
        # small items: their centre. Wide ones: stay near where you look, inside the item
        def pull(v, lo, hi):
            middle, slack = (lo + hi) / 2, max((hi - lo) / 2 - 24 * self.scale, 0)
            return min(max(v, middle - slack), middle + slack)
        return pull(x, r[0], r[2]), pull(y, r[1], r[3])

    def nearest(self, auto, x, y):
        best, best_d = None, 60 * self.scale          # how far the magnet reaches
        for radius, count in ((0, 1), (28, 8), (56, 8)):
            for i in range(count):
                a = 2 * math.pi * i / count
                c = auto.ControlFromPoint(int(x + radius * self.scale * math.cos(a)),
                                          int(y + radius * self.scale * math.sin(a)))
                for _ in range(3):                    # an icon or label often sits inside the button
                    if not c or c.ControlTypeName in CLICKABLE: break
                    c = c.GetParentControl()
                if not c or c.ControlTypeName not in CLICKABLE: continue
                b = c.BoundingRectangle
                w, h = b.right - b.left, b.bottom - b.top
                if not (0 < w <= 500 * self.scale and 0 < h <= 180 * self.scale): continue
                r = (b.left, b.top, b.right, b.bottom)
                d = distance(x, y, r)
                if d < best_d: best, best_d = r, d
            if best_d == 0: break
        return best

    def run(self):
        try:
            import uiautomation as auto
            with auto.UIAutomationInitializerInThread():
                while True:
                    time.sleep(.08)
                    if time.monotonic() - self.asked > .5: continue     # not in use
                    try:
                        self.rect, self.found = self.nearest(auto, *self.point), time.monotonic()
                    except Exception:
                        self.rect = None              # the window under the cursor closed
        except Exception as e:
            self.error = str(e)
