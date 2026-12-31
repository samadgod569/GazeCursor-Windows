"""Rounded buttons, switches and sliders, plus Windows title bar and app icon."""
import ctypes, os
from tkinter import ttk
from PIL import Image, ImageDraw, ImageTk
import onboarding as o

def chrome(root, dark):
    """Match the Windows title bar to the theme."""
    try:
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetAncestor(root.winfo_id(), 2)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(ctypes.c_int(dark)), 4)
    except (AttributeError, OSError):
        pass

def icon(root):
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("GazeCursor.App")
    except (AttributeError, OSError):
        pass
    try:
        with Image.open(os.path.join(o.ASSETS, "icon.ico")) as im:
            root._icon = ImageTk.PhotoImage(im.convert("RGBA"))
        root.iconphoto(True, root._icon)
    except OSError:
        pass

def _pill(w, h, fill, outline=None, knob=None, knob_x=0):
    n = 4
    img = Image.new("RGBA", (w * n, h * n), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w*n - 1, h*n - 1), min(w, h) * n // 2 if knob or w == h else 10*n,
                        fill=fill, outline=outline, width=n)
    if knob:
        d.ellipse(((knob_x + 3)*n, 3*n, (knob_x + h - 3)*n, (h - 3)*n), fill=knob)
    return img.resize((w, h), Image.LANCZOS)

def apply(root, dark):
    st = ttk.Style(root)
    if not hasattr(root, "_art"): root._art = {}
    p = "D" if dark else "L"
    if p not in root._art:                    # ttk elements can only be created once
        art = root._art[p] = []
        def make(*a, **k):
            art.append(ImageTk.PhotoImage(_pill(*a, **k))); return art[-1]
        for name, fill, hover, line in (("Btn", o.PANEL, o.LINE, o.LINE), ("Go", o.TEXT, o.MUTED, o.TEXT)):
            st.element_create(f"{p}{name}.button", "image", make(32, 32, fill, line),
                              ("active", make(32, 32, hover, line)), ("focus", make(32, 32, fill, o.MUTED)),
                              border=12, padding=2, sticky="nsew")
        on = make(40, 22, o.TEXT, knob=o.BG, knob_x=18)
        st.element_create(f"{p}.switch", "image", make(40, 22, o.LINE, knob=o.BG), ("selected", on),
                          width=50, sticky="w")
        st.element_create(f"{p}.slider", "image", make(18, 18, o.TEXT))
        st.element_create(f"{p}.trough", "image", make(24, 4, o.LINE), border=(3, 0), sticky="ew")
    for style, name in (("TButton", "Btn"), ("Start.TButton", "Go")):
        st.layout(style, [(f"{p}{name}.button", {"sticky": "nsew", "children": [
            ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})]})])
    st.configure("TButton", padding=(14, 8), anchor="center", background=o.BG, foreground=o.TEXT)
    st.configure("Start.TButton", padding=14, background=o.BG, foreground=o.BG, font=("Segoe UI Semibold", 16))
    st.map("TButton", background=[])
    st.map("Start.TButton", background=[])
    st.layout("TCheckbutton", [("Checkbutton.padding", {"sticky": "nsew", "children": [
        (f"{p}.switch", {"side": "left"}), ("Checkbutton.label", {"side": "left"})]})])
    st.layout("Horizontal.TScale", [(f"{p}.trough", {"sticky": "ew"}),
                                    (f"{p}.slider", {"side": "left", "sticky": ""})])
    st.configure("Horizontal.TScale", background=o.BG)
