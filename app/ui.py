"""Systeme de design Clotera : couleurs, animations et composants."""
import math
import time
import tkinter as tk
from tkinter import ttk

import customtkinter as ctk
import pytweening

# (clair, sombre)
BG = ("#F3F5FA", "#0B1020")
SURFACE = ("#FFFFFF", "#131A2E")
SURFACE_2 = ("#EEF1F8", "#1B2440")
BORDER = ("#E2E7F1", "#243052")
TEXT = ("#111827", "#EEF2FF")
MUTED = ("#64748B", "#8B96B5")
PRIMARY = ("#4F46E5", "#6366F1")
PRIMARY_HOVER = ("#4338CA", "#4F46E5")
SUCCESS = ("#059669", "#34D399")
WARNING = ("#D97706", "#FBBF24")
DANGER = ("#DC2626", "#F87171")
INFO = ("#0284C7", "#38BDF8")
SIDEBAR = "#0F1530"

FONT = "Segoe UI"
FONT_BOLD = "Segoe UI Semibold"
ICON_FONT = "Segoe MDL2 Assets"  # police d'icones fournie avec Windows
ICONS = {"home": "", "people": "", "play": "", "report": "",
         "settings": "", "audit": "", "logout": "",
         "theme": "", "search": "", "ok": "", "error": "",
         "warning": "", "info": "", "lock": "",
         "download": "", "money": "", "check": "",
         "calendar": "", "scale": ""}
KINDS = {"success": (SUCCESS, "ok"), "error": (DANGER, "error"),
         "warning": (WARNING, "warning"), "info": (INFO, "info"),
         "denied": (DANGER, "lock")}


def pick(color):
    """Couleur d'un couple (clair, sombre), pour les widgets Tkinter classiques."""
    if isinstance(color, str):
        return color
    return color[1] if ctk.get_appearance_mode() == "Dark" else color[0]


def scale_of(widget):
    return ctk.ScalingTracker.get_widget_scaling(widget)


def font(size, bold=False):
    return (FONT_BOLD if bold else FONT, size)


def label(parent, text="", size=13, color=TEXT, bold=False, **kw):
    return ctk.CTkLabel(parent, text=text, font=font(size, bold), text_color=color, **kw)


def icon(parent, name, size=16, color=TEXT, **kw):
    return ctk.CTkLabel(parent, text=ICONS[name], font=(ICON_FONT, size),
                        text_color=color, **kw)


def card(parent, **kw):
    options = dict(fg_color=SURFACE, corner_radius=16, border_width=1,
                   border_color=BORDER)
    options.update(kw)
    return ctk.CTkFrame(parent, **options)


def button(parent, text, command=None, kind="primary", **kw):
    styles = {
        "primary": dict(fg_color=PRIMARY, hover_color=PRIMARY_HOVER, text_color="#FFFFFF"),
        "soft": dict(fg_color=SURFACE_2, hover_color=BORDER, text_color=TEXT),
        "danger": dict(fg_color=DANGER, hover_color=("#B91C1C", "#EF4444"),
                       text_color="#FFFFFF"),
    }
    options = dict(height=40, corner_radius=10, font=font(13, True))
    options.update(styles[kind])
    options.update(kw)
    return ctk.CTkButton(parent, text=text, command=command, **options)


def tween(widget, duration, update, done=None, ease=pytweening.easeOutCubic):
    """Animation basee sur le temps, sans bloquer la fenetre."""
    start = time.perf_counter()

    def step():
        if not widget.winfo_exists():
            return
        t = min((time.perf_counter() - start) * 1000 / duration, 1.0)
        update(ease(t))
        if t < 1:
            widget.after(15, step)
        elif done:
            done()

    step()


class Toaster:
    """Notifications animees en haut a droite."""

    def __init__(self, app):
        self.app = app
        self.items = []

    def show(self, kind, title, text="", duration=4500):
        color, symbol = KINDS[kind]
        self.items = [i for i in self.items if i.winfo_exists()]
        while len(self.items) >= 3:
            self.items.pop(0).destroy()
        box = card(self.app, width=390, height=92, border_color=color)
        badge = ctk.CTkFrame(box, width=40, height=40, corner_radius=20, fg_color=color)
        badge.place(x=16, y=24)
        icon(badge, symbol, 16, "#FFFFFF").place(relx=0.5, rely=0.5, anchor="center")
        label(box, title, 14, bold=True, height=20).place(x=70, y=14)
        label(box, text, 12, MUTED, height=36, width=270, wraplength=270,
              justify="left", anchor="nw").place(x=70, y=36)
        ctk.CTkButton(box, text=ICONS["error"], font=(ICON_FONT, 10), width=24,
                      height=24, fg_color="transparent", hover_color=SURFACE_2,
                      text_color=MUTED, command=lambda: self.close(box)
                      ).place(x=354, y=10)
        timer = ctk.CTkProgressBar(box, width=358, height=3, progress_color=color,
                                   fg_color=SURFACE)
        timer.set(1)
        timer.place(x=16, y=84)
        self.items.append(box)
        self.arrange()
        box.lift()
        tween(box, 350, lambda p: box.place(
            relx=1.0, x=420 - 440 * p, y=box.target_y, anchor="ne"),
            ease=pytweening.easeOutBack)
        tween(timer, duration, lambda p: timer.set(1 - p),
              done=lambda: self.close(box), ease=pytweening.linear)

    def arrange(self):
        for number, box in enumerate(self.items):
            box.target_y = 20 + number * 104
            box.place(relx=1.0, x=-20, y=box.target_y, anchor="ne")

    def close(self, box):
        if not box.winfo_exists() or getattr(box, "closing", False):
            return
        box.closing = True

        def finish():
            if box in self.items:
                self.items.remove(box)
            box.destroy()
            self.items = [i for i in self.items if i.winfo_exists()]
            self.arrange()

        tween(box, 250, lambda p: box.place(
            relx=1.0, x=-20 + 440 * p, y=box.target_y, anchor="ne"),
            done=finish, ease=pytweening.easeInCubic)


class Dialog(ctk.CTkFrame):
    """Fenetre de dialogue dans l'application (remplace les popups Windows)."""

    def __init__(self, app, kind, title, text, hint="", confirm=None,
                 confirm_text="Confirmer"):
        super().__init__(app, fg_color=("#CBD2E1", "#05081A"), corner_radius=0)
        color, symbol = KINDS[kind]
        self.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.lift()
        box = card(self, width=460, height=330, corner_radius=22)
        halo = ctk.CTkFrame(box, width=72, height=72, corner_radius=36, fg_color=color)
        halo.place(relx=0.5, y=62, anchor="center")
        icon(halo, symbol, 28, "#FFFFFF").place(relx=0.5, rely=0.5, anchor="center")
        label(box, title, 20, bold=True).place(relx=0.5, y=125, anchor="center")
        label(box, text, 13, TEXT, wraplength=390, height=50).place(
            relx=0.5, y=170, anchor="center")
        label(box, hint, 12, MUTED, wraplength=390, height=40).place(
            relx=0.5, y=222, anchor="center")

        def accept():
            self.destroy()
            if confirm:
                confirm()

        if confirm:
            button(box, "Annuler", self.destroy, "soft", width=180).place(
                x=40, y=265)
            main = button(box, confirm_text, accept, width=180)
            main.place(x=240, y=265)
        else:
            main = button(box, "J'ai compris", self.destroy, width=380)
            main.place(x=40, y=265)
        self.bind("<Escape>", lambda _e: self.destroy())
        self.focus_set()
        tween(box, 380, lambda p: box.place(relx=0.5, rely=0.65 - 0.15 * p,
                                            anchor="center"),
              ease=pytweening.easeOutBack)


class StatCard(ctk.CTkFrame):
    def __init__(self, parent, title, value, symbol, color, formatter=str):
        super().__init__(parent, fg_color=SURFACE, corner_radius=16, border_width=1,
                         border_color=BORDER, height=124)
        self.pack_propagate(False)
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=18, pady=(16, 0))
        label(top, title, 12, MUTED).pack(side="left")
        badge = ctk.CTkFrame(top, width=34, height=34, corner_radius=10,
                             fg_color=SURFACE_2)
        badge.pack(side="right")
        icon(badge, symbol, 15, color).place(relx=0.5, rely=0.5, anchor="center")
        number = label(self, "", 28, color, bold=True)
        number.pack(anchor="w", padx=18, pady=(6, 0))
        if isinstance(value, int):
            tween(number, 700, lambda p: number.configure(
                text=formatter(round(value * p))))
        else:
            number.configure(text=formatter(value))


class DataTable(ctk.CTkFrame):
    def __init__(self, parent, columns, height=8, widths=None, empty="Aucune donnee"):
        super().__init__(parent, fg_color=SURFACE, corner_radius=16, border_width=1,
                         border_color=BORDER)
        s = scale_of(self)
        style = ttk.Style(self)
        style.theme_use("clam")
        style.layout("C.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        style.configure("C.Treeview", background=pick(SURFACE),
                        fieldbackground=pick(SURFACE), foreground=pick(TEXT),
                        rowheight=int(36 * s), borderwidth=0,
                        font=(FONT, -int(13 * s)))
        style.configure("C.Treeview.Heading", background=pick(SURFACE_2),
                        foreground=pick(MUTED), relief="flat", borderwidth=0,
                        padding=(8, int(9 * s)), font=(FONT_BOLD, -int(12 * s)))
        style.map("C.Treeview", background=[("selected", pick(PRIMARY))],
                  foreground=[("selected", "#FFFFFF")])
        style.map("C.Treeview.Heading", background=[("active", pick(SURFACE_2))])
        self.tree = ttk.Treeview(self, columns=columns, show="headings",
                                 height=height, style="C.Treeview")
        for number, column in enumerate(columns):
            width = widths[number] if widths else 110
            self.tree.heading(column, text=column.upper())
            self.tree.column(column, width=int(width * s), minwidth=int(60 * s),
                             anchor="w")
        bar = ctk.CTkScrollbar(self, command=self.tree.yview, button_color=BORDER)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y", padx=(0, 6), pady=10)
        self.tree.pack(fill="both", expand=True, padx=(10, 0), pady=10)
        self.tree.tag_configure("odd", background=pick(("#F8FAFD", "#172037")))
        for name, color in (("good", SUCCESS), ("warn", WARNING), ("bad", DANGER)):
            self.tree.tag_configure(name, foreground=pick(color))
        self.empty = label(self, empty, 13, MUTED, fg_color=SURFACE)

    def set_rows(self, rows, tags=None):
        self.tree.delete(*self.tree.get_children())
        for number, row in enumerate(rows):
            marks = ["odd"] if number % 2 else []
            if tags and tags[number]:
                marks.append(tags[number])
            self.tree.insert("", "end", values=row, tags=marks)
        if rows:
            self.empty.place_forget()
        else:
            self.empty.place(relx=0.5, rely=0.6, anchor="center")


class BarChart(tk.Canvas):
    """Barres groupees animees."""
    SERIES = (("Interets", SUCCESS), ("Agios", WARNING), ("Frais", PRIMARY))

    def __init__(self, parent, data):
        super().__init__(parent, bg=pick(SURFACE), highlightthickness=0, height=240)
        self.data, self.progress = data, 0.0
        self.bind("<Configure>", lambda _e: self.draw())
        tween(self, 800, self.animate)

    def animate(self, p):
        self.progress = p
        self.draw()

    def draw(self):
        self.delete("all")
        s = scale_of(self)
        width, height = self.winfo_width(), self.winfo_height()
        if width < 100 or height < 100:
            return
        small, bold = (FONT, -int(11 * s)), (FONT_BOLD, -int(12 * s))
        left, right, top, bottom = 55 * s, width - 15 * s, 40 * s, height - 30 * s
        highest = max([float(v) for row in self.data for v in row[1:]] + [1.0]) * 1.15
        for step in range(5):
            y = bottom - (bottom - top) * step / 4
            self.create_line(left, y, right, y, fill=pick(BORDER))
            self.create_text(left - 8 * s, y, text=f"{highest * step / 4:.0f}",
                             anchor="e", fill=pick(MUTED), font=small)
        x = left
        for name, color in self.SERIES:
            self.create_oval(x, 12 * s, x + 9 * s, 21 * s, fill=pick(color), outline="")
            self.create_text(x + 15 * s, 16 * s, text=name, anchor="w",
                             fill=pick(MUTED), font=small)
            x += 90 * s
        group = (right - left) / max(len(self.data), 1)
        bar = min(34 * s, group / 5)
        for index, row in enumerate(self.data):
            middle = left + group * (index + 0.5)
            for number, (_name, color) in enumerate(self.SERIES):
                value = float(row[number + 1])  # affichage seulement
                x0 = middle + (number - 1) * (bar + 8 * s) - bar / 2
                y0 = bottom - (bottom - top) * value / highest * self.progress
                if value > 0:
                    radius = min(bar / 2, (bottom - y0) / 2)
                    self.create_oval(x0, y0, x0 + bar, y0 + 2 * radius,
                                     fill=pick(color), outline="")
                    self.create_rectangle(x0, y0 + radius, x0 + bar, bottom,
                                          fill=pick(color), outline="")
                    self.create_text(x0 + bar / 2, y0 - 9 * s, text=f"{value:.2f}",
                                     fill=pick(TEXT), font=small)
            self.create_text(middle, bottom + 16 * s, text=row[0],
                             fill=pick(TEXT), font=bold)


def resample(points, count=120):
    """Place 'count' points reguliers sur le contour, en partant du haut."""
    closed = points + points[:1]
    lengths = [math.dist(a, b) for a, b in zip(closed, closed[1:])]
    total, result, index, passed = sum(lengths), [], 0, 0.0
    for i in range(count):
        target = total * i / count
        while passed + lengths[index] < target:
            passed += lengths[index]
            index += 1
        t = (target - passed) / lengths[index]
        (x1, y1), (x2, y2) = closed[index], closed[index + 1]
        result.append((x1 + (x2 - x1) * t, y1 + (y2 - y1) * t))
    start = min(range(count), key=lambda i: abs(math.atan2(result[i][0], -result[i][1])))
    return result[start:] + result[:start]


CIRCLE = resample([(math.sin(2 * math.pi * i / 120), -math.cos(2 * math.pi * i / 120))
                   for i in range(120)])
CHECK = resample([(-0.9, 0.05), (-0.6, -0.25), (-0.28, 0.07), (0.6, -0.75),
                  (0.9, -0.45), (-0.28, 0.72)])
CROSS = resample([(-0.55, -0.85), (0, -0.3), (0.55, -0.85), (0.85, -0.55),
                  (0.3, 0), (0.85, 0.55), (0.55, 0.85), (0, 0.3),
                  (-0.55, 0.85), (-0.85, 0.55), (-0.3, 0), (-0.85, -0.55)])


class MorphIcon(tk.Canvas):
    """Cercle -> chargement -> coche (succes) ou croix (refus)."""

    def __init__(self, parent, size=110):
        s = scale_of(parent)
        self.px = int(size * s)
        super().__init__(parent, width=self.px, height=self.px,
                         bg=pick(SURFACE), highlightthickness=0)
        self.spinning = False
        self.shape = self.create_polygon(self.coords_of(CIRCLE), fill=pick(PRIMARY),
                                         outline="")
        pad = 12 * s
        self.arc = self.create_arc(pad, pad, self.px - pad, self.px - pad,
                                   style="arc", width=9 * s, extent=100,
                                   outline=pick(PRIMARY), state="hidden")

    def coords_of(self, points):
        half = self.px / 2
        return [v for x, y in points
                for v in (half + x * half * 0.78, half + y * half * 0.78)]

    def spin(self):
        self.spinning = True
        self.itemconfigure(self.shape, state="hidden")
        self.itemconfigure(self.arc, state="normal")

        def turn(angle=90):
            if not self.winfo_exists() or not self.spinning:
                return
            self.itemconfigure(self.arc, start=angle)
            self.after(16, turn, (angle - 9) % 360)

        turn()

    def finish(self, success):
        self.spinning = False
        self.itemconfigure(self.arc, state="hidden")
        self.itemconfigure(self.shape, state="normal",
                           fill=pick(SUCCESS if success else DANGER))
        target = CHECK if success else CROSS

        def update(p):
            self.coords(self.shape, *self.coords_of(
                [(a + (c - a) * p, b + (d - b) * p)
                 for (a, b), (c, d) in zip(CIRCLE, target)]))

        tween(self, 600, update, ease=pytweening.easeInOutCubic)
