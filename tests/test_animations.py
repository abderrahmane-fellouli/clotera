"""Phase 0.4: sliding card, shape morph and Lottie animation."""
import json
import math

import customtkinter as ctk
import pytweening
from rlottie_python import LottieAnimation

POINTS = 100  # both shapes use the same number of points, in the same order


def shape(star):
    pts = []
    for i in range(POINTS):
        angle = 2 * math.pi * i / POINTS - math.pi / 2
        radius = 60
        if star:  # 5 branches: radius goes between 70 (tip) and 30 (hollow)
            step = (i % 20) / 20
            radius = 30 + 40 * abs(1 - 2 * step)
        pts.append((100 + radius * math.cos(angle), 80 + radius * math.sin(angle)))
    return pts


def pulse_json():
    """A small Lottie animation made for this test (no download needed)."""
    def fixed(value):
        return {"a": 0, "k": value}

    def key(time, size):
        return {"t": time, "s": [size, size, 100],
                "i": {"x": [0.5], "y": [1]}, "o": {"x": [0.5], "y": [0]}}

    transform = {"ty": "tr", "p": fixed([0, 0]), "a": fixed([0, 0]),
                 "s": fixed([100, 100]), "r": fixed(0), "o": fixed(100)}
    circle = {"ty": "el", "p": fixed([0, 0]), "s": fixed([90, 90])}
    fill = {"ty": "fl", "c": fixed([0.13, 0.77, 0.37, 1]), "o": fixed(100)}
    layer = {
        "ddd": 0, "ind": 1, "ty": 4, "ip": 0, "op": 60, "st": 0,
        "ks": {"o": fixed(100), "r": fixed(0), "p": fixed([60, 60, 0]),
               "a": fixed([0, 0, 0]),
               "s": {"a": 1, "k": [key(0, 50), key(30, 100), key(60, 50)]}},
        "shapes": [{"ty": "gr", "it": [circle, fill, transform]}],
    }
    return json.dumps({"v": "5.7.0", "fr": 30, "ip": 0, "op": 60,
                       "w": 120, "h": 120, "layers": [layer]})


def tween(widget, duration_ms, update, done=None, elapsed=0):
    """Call update(progress) until the end, without freezing the window."""
    t = min(elapsed / duration_ms, 1.0)
    update(pytweening.easeInOutCubic(t))
    if t < 1:
        widget.after(16, tween, widget, duration_ms, update, done, elapsed + 16)
    elif done:
        done()


class Demo(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Phase 0 - animation test")
        self.geometry("700x520")
        self.minsize(600, 480)

        self.card = ctk.CTkFrame(self, width=520, height=360, corner_radius=18)
        self.card.place(relx=0.5, rely=1.5, anchor="center")

        ctk.CTkLabel(self.card, text="Sliding card",
                     font=ctk.CTkFont(size=22, weight="bold")).place(
                         relx=0.5, y=35, anchor="center")

        # a plain Canvas does not follow the CustomTkinter theme, so set its colour
        self.canvas = ctk.CTkCanvas(self.card, width=200, height=160,
                                    bg="#2b2b2b", highlightthickness=0)
        self.canvas.place(relx=0.28, rely=0.48, anchor="center")
        self.circle, self.star = shape(False), shape(True)
        self.is_star = False
        self.busy = False
        self.polygon = self.canvas.create_polygon(
            [c for p in self.circle for c in p], fill="#3b82f6", outline="")

        self.lottie_label = ctk.CTkLabel(self.card, text="")
        self.lottie_label.place(relx=0.72, rely=0.48, anchor="center")
        animation = LottieAnimation.from_data(data=pulse_json())
        total = animation.lottie_animation_get_totalframe()
        self.delay = max(1, round(1000 / animation.lottie_animation_get_framerate()))
        self.frames = []
        for number in range(total):
            image = animation.render_pillow_frame(frame_num=number).copy()
            self.frames.append(ctk.CTkImage(image, size=image.size))
        self.play(0)

        ctk.CTkButton(self.card, text="Morph", command=self.morph).place(
            relx=0.28, rely=0.85, anchor="center")
        ctk.CTkButton(self.card, text="Replay slide", command=self.slide).place(
            relx=0.72, rely=0.85, anchor="center")

        ctk.set_appearance_mode("dark")
        self.after(300, self.slide)

    def slide(self):
        tween(self, 400, lambda p: self.card.place_configure(rely=1.5 - p))

    def play(self, number):
        self.lottie_label.configure(image=self.frames[number])
        self.after(self.delay, self.play, (number + 1) % len(self.frames))

    def morph(self):
        if self.busy:
            return
        self.busy = True
        start, end = ((self.star, self.circle) if self.is_star
                      else (self.circle, self.star))

        def update(p):
            coords = []
            for (x1, y1), (x2, y2) in zip(start, end):
                coords += [x1 + (x2 - x1) * p, y1 + (y2 - y1) * p]
            self.canvas.coords(self.polygon, *coords)

        def done():
            self.is_star = not self.is_star
            self.busy = False

        tween(self, 400, update, done)


if __name__ == "__main__":
    ctk.set_appearance_mode("dark")
    Demo().mainloop()
