# -*- coding: utf-8 -*-
"""
ФЕЙКОВЫЙ «ВИРУС» — длинный хоррор-прикол для Windows.

Это НЕ вирус: ничего не заражает, не крадёт данные, не трогает системные
файлы. Все эффекты — обычные окна поверх экрана. Звуки генерируются
программой (без внешних файлов). В конце сценария — перезагрузка ПК,
которую можно отменить двойным кликом по кнопке в правом верхнем углу
или командой `shutdown /a`.

Сценарий:
  1. Выбор музыки -> "Вы уверены?".
  2. Чёрный экран 2 сек.
  3. Обои с отгибаемым углом: матрица -> страшное лицо -> задёргивание.
  4. Надпись "Больше никогда не отгибай обои".
  5. Второй отгиб -> скример №1 + визг.
  6. Глитч/искажения экрана + низкий рык.
  7. Фейковый BSOD + удар.
  8. Скример №2 + стробоскоп + визг.
  9. Финальная надпись.
 10. Разбитый экран (клик проходит сквозь), обратный отсчёт 12 сек.
 11. Перезагрузка (или отмена).
"""

import os
import sys
import math
import random
import ctypes
import struct
import wave
import tempfile
import traceback
import subprocess
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageDraw, ImageTk, ImageChops, ImageOps

# --- глобалы ---
root = None
W = H = 0
wallpaper = None
scary = None
faces = []
pygame_ok = False

state = {
    "peel": 0.0,
    "dragging": False,
    "phase": "idle",
    "show_face": False,
    "cancelled": False,
}

label = None
peel_win = None
broken_win = None
button_win = None
cd_var = None
sfx = {}


# ---------------------------------------------------------------------------
# Вспомогательное
# ---------------------------------------------------------------------------

def wm_attr(win, *args):
    """Атрибуты окна через прямой Tcl-вызов: работает на любой версии Python."""
    try:
        win.tk.call("wm", "attributes", win._w, *args)
    except Exception:
        pass


def install_error_hook():
    """Пишем traceback в error_log.txt рядом с exe и показываем окно."""
    def hook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            base = os.path.dirname(os.path.abspath(
                sys.executable if getattr(sys, "frozen", False) else __file__))
            with open(os.path.join(base, "error_log.txt"), "w", encoding="utf-8") as f:
                f.write(text)
        except Exception:
            pass
        try:
            if root is not None:
                messagebox.showerror("Ошибка", text[-1200:])
        except Exception:
            pass
    sys.excepthook = hook


def load_wallpaper(w, h):
    """Текущие обои Windows через SystemParametersInfo."""
    img = None
    try:
        buf = ctypes.create_unicode_buffer(1024)
        ctypes.windll.user32.SystemParametersInfoW(0x0073, 1024, buf, 0)
        path = buf.value
        if path and os.path.exists(path):
            img = Image.open(path).convert("RGB")
    except Exception:
        pass
    if img is None:
        img = Image.new("RGB", (w, h), (18, 22, 32))

    iw, ih = img.size
    scale = max(w / iw, h / ih)
    nw, nh = int(iw * scale) + 1, int(ih * scale) + 1
    img = img.resize((nw, nh))
    left, top = (nw - w) // 2, (nh - h) // 2
    return img.crop((left, top, left + w, top + h))


def make_scary_face(size, variant=0):
    """Лицо: тёмное, со светящимися глазами. variant меняет «образ»."""
    s = int(size)
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    d.ellipse([s * 0.10, s * 0.06, s * 0.90, s * 0.99], fill=(7, 7, 10, 255))
    d.ellipse([s * 0.18, s * 0.16, s * 0.82, s * 0.94], fill=(13, 12, 16, 255))

    if variant % 2 == 0:
        glow = (255, 18, 18)          # красные глаза
        tear = (150, 0, 0)
    else:
        glow = (225, 225, 255)        # белые / ледяные глаза
        tear = (120, 130, 170)

    def eye(cx, cy, scale=1.0):
        for r, a in ((s * 0.16 * scale, 30), (s * 0.11 * scale, 70),
                     (s * 0.07 * scale, 150), (s * 0.045 * scale, 225)):
            d.ellipse([cx - r, cy - r, cx + r, cy + r],
                      fill=(glow[0], glow[1], glow[2], a))
        pr = s * 0.014 * scale
        d.ellipse([cx - pr, cy - pr, cx + pr, cy + pr], fill=(0, 0, 0, 255))
        d.line([cx - s * 0.05, cy + s * 0.07,
                cx + s * 0.04, cy + s * 0.12],
               fill=(tear[0], tear[1], tear[2], 160),
               width=max(1, int(s * 0.012)))

    eye(s * 0.34, s * 0.41)
    eye(s * 0.66, s * 0.41)
    if variant >= 2:
        eye(s * 0.50, s * 0.19, 0.7)   # третий глаз
        eye(s * 0.50, s * 0.62, 0.7)

    d.polygon([(s * 0.30, s * 0.72), (s * 0.70, s * 0.72),
               (s * 0.60, s * 0.88), (s * 0.40, s * 0.88)],
              fill=(28, 0, 0, 255))
    for i in range(6):
        x = s * 0.35 + i * s * 0.052
        d.rectangle([x, s * 0.72, x + s * 0.022, s * 0.765],
                    fill=(190, 190, 195, 255))
        d.rectangle([x, s * 0.835, x + s * 0.022, s * 0.875],
                    fill=(150, 150, 155, 255))

    for _ in range(38):
        x1 = random.uniform(s * 0.18, s * 0.82)
        y1 = random.uniform(s * 0.18, s * 0.92)
        x2 = x1 + random.uniform(-s * 0.09, s * 0.09)
        y2 = y1 + random.uniform(-s * 0.09, s * 0.09)
        d.line([x1, y1, x2, y2], fill=(tear[0], 0, 0, 130),
               width=max(1, int(s * 0.004)))
    return img


def make_matrix(w, h):
    """Зелёная «матрица» под обоями."""
    sw, sh = max(1, w // 5), max(1, h // 5)
    img = Image.new("RGB", (sw, sh), (0, 0, 0))
    d = ImageDraw.Draw(img)
    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ<>/*+={}[]"
    for y in range(0, sh, 9):
        g = random.randint(70, 255)
        for x in range(0, sw, 8):
            if random.random() < 0.5:
                d.text((x, y), random.choice(chars), fill=(0, g, 35))
    return img.resize((w, h), Image.NEAREST)


def make_clickthrough(win):
    """Окно пропускает клики — ПК остаётся рабочим под разбитым экраном."""
    try:
        user32 = ctypes.windll.user32
        hwnd = int(str(win.winfo_id()), 0)
        user32.GetParent.argtypes = [ctypes.c_void_p]
        user32.GetParent.restype = ctypes.c_void_p
        parent = user32.GetParent(hwnd)
        if parent:
            hwnd = parent

        GWL_EXSTYLE = -20
        WS_EX_LAYERED = 0x80000
        WS_EX_TRANSPARENT = 0x20
        if hasattr(user32, "GetWindowLongPtrW"):
            get, put = user32.GetWindowLongPtrW, user32.SetWindowLongPtrW
            get.restype = ctypes.c_void_p
            put.restype = ctypes.c_void_p
        else:
            get, put = user32.GetWindowLongW, user32.SetWindowLongW
            get.restype = ctypes.c_long
            put.restype = ctypes.c_long
        get.argtypes = [ctypes.c_void_p, ctypes.c_int]
        put.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        style = get(hwnd, GWL_EXSTYLE)
        put(hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED | WS_EX_TRANSPARENT)

        user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                        ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int,
                                        ctypes.c_uint]
        user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0,
                            0x0001 | 0x0002 | 0x0004 | 0x0020)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Звук (генерируется без внешних файлов)
# ---------------------------------------------------------------------------

def write_sound(path, kind, dur):
    """Процедурный WAV: визг, рык, удар, строб."""
    sr = 22050
    n = int(sr * dur)
    rng = random.Random(sum(ord(c) for c in kind) * 7919)
    data = bytearray()
    for i in range(n):
        t = i / sr
        p = i / n
        if kind == "screech":
            f = 600 + 2400 * p + 250 * math.sin(t * 23)
            v = (0.55 * math.sin(2 * math.pi * f * t) +
                 0.30 * math.sin(2 * math.pi * f * 1.47 * t) +
                 0.25 * rng.uniform(-1, 1))
            a = (1 - p) ** 0.7
        elif kind == "growl":
            f = 65 + 35 * math.sin(t * 9)
            v = (0.60 * math.sin(2 * math.pi * f * t) *
                 (0.6 + 0.4 * math.sin(2 * math.pi * 11 * t)) +
                 0.15 * rng.uniform(-1, 1))
            a = (1 - p) ** 0.4
        elif kind == "strobe":
            f = 300 + 1800 * (0.5 + 0.5 * math.sin(t * 40))
            v = 0.5 * math.sin(2 * math.pi * f * t) + 0.4 * rng.uniform(-1, 1)
            a = 0.55 + 0.45 * math.sin(2 * math.pi * 18 * t)
        else:  # boom
            v = 0.7 * rng.uniform(-1, 1) + 0.3 * math.sin(2 * math.pi * 45 * t)
            a = math.exp(-4 * p)
        s = max(-1.0, min(1.0, v * a))
        data += struct.pack("<h", int(s * 32000))
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(bytes(data))


def build_sfx():
    global pygame_ok
    try:
        import pygame
        if not pygame.mixer.get_init():
            pygame.mixer.init()
        pygame_ok = True
        for name, dur in (("screech", 2.2), ("growl", 2.6),
                          ("strobe", 2.0), ("boom", 1.3)):
            try:
                path = os.path.join(tempfile.gettempdir(), "fv_%s.wav" % name)
                write_sound(path, name, dur)
                snd = pygame.mixer.Sound(path)
                snd.set_volume(0.9 if name in ("screech", "strobe") else 0.8)
                sfx[name] = snd
            except Exception:
                pass
    except Exception:
        pass


def play_sfx(name):
    snd = sfx.get(name)
    if snd is not None:
        try:
            snd.play()
        except Exception:
            pass


def play_music(path):
    try:
        import pygame
        pygame.mixer.init()
        pygame.mixer.music.load(path)
        pygame.mixer.music.play(-1)
    except Exception as exc:
        print("Не удалось включить музыку:", exc)


def stop_music():
    try:
        import pygame
        pygame.mixer.music.stop()
    except Exception:
        pass


def stop_all_sounds():
    try:
        import pygame
        pygame.mixer.stop()
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Кадры и окна
# ---------------------------------------------------------------------------

def set_frame(img):
    global label
    if label is None:
        return
    label.configure(image=img)
    label.image = img


def big_text(img, text, y, tone=(255, 255, 255), width=900, height=96):
    tmp = Image.new("RGB", (width, 64), (0, 0, 0))
    d = ImageDraw.Draw(tmp)
    d.text((6, 8), text, fill=(255, 255, 255))
    tmp = tmp.resize((W, height), Image.NEAREST)
    if tone != (255, 255, 255):
        tmp = Image.blend(tmp, Image.new("RGB", (W, height), tone), 0.35)
    img.paste(tmp, (0, y))


def show_black_then_peel():
    black = tk.Toplevel(root)
    wm_attr(black, "-fullscreen", True, "-topmost", True)
    black.configure(bg="black")
    black.lift()
    black.after(2000, lambda: (black.destroy(), open_peel(first=True)))


def compose_peel_frame(d, show_face):
    base = wallpaper.copy()
    d = int(max(0, float(d)))
    if d > 2:
        matrix = make_matrix(W, H)
        mask = Image.new("L", (W, H), 0)
        md = ImageDraw.Draw(mask)
        md.polygon([(W, 0), (W - d, 0), (W, d)], fill=255)
        base.paste(matrix, (0, 0), mask)

        fd = ImageDraw.Draw(base)
        fd.polygon([(W - d + 5, 5), (W + 5, d + 5), (W - d + 5, d + 5)],
                   fill=(0, 0, 0))
        fd.polygon([(W - d, 0), (W, d), (W - d, d)], fill=(26, 26, 31))
        fd.line([(W - d, 0), (W, d), (W - d, d), (W - d, 0)],
                fill=(78, 78, 88), width=2)

        if show_face:
            fs = min(int(d * 1.25), min(W, H))
            face = scary.resize((fs, fs))
            cx, cy = W - d * 0.55, d * 0.55
            base.paste(face, (int(cx - fs / 2), int(cy - fs / 2)), face)
    return ImageTk.PhotoImage(base)


def tick():
    if state["phase"] not in ("peel", "peel2"):
        return
    set_frame(compose_peel_frame(state["peel"], state["show_face"]))
    peel_win.after(66, tick)


def open_peel(first=True):
    global peel_win, label
    state["peel"] = 0.0
    state["dragging"] = False
    state["show_face"] = False
    state["phase"] = "peel" if first else "peel2"

    peel_win = tk.Toplevel(root)
    wm_attr(peel_win, "-fullscreen", True, "-topmost", True)
    peel_win.overrideredirect(True)
    peel_win.configure(bg="black")

    label = tk.Label(peel_win, bd=0)
    label.pack(fill="both", expand=True)

    peel_win.bind("<ButtonPress-1>", on_press)
    peel_win.bind("<B1-Motion>", on_move)
    peel_win.bind("<ButtonRelease-1>", on_release)
    peel_win.bind("<Escape>", lambda e: restore())
    peel_win.focus_force()
    tick()


def on_press(e):
    if e.x > W - 280 and e.y < 280:
        state["dragging"] = True


def on_move(e):
    if state["dragging"]:
        d = max(W - e.x, e.y)
        state["peel"] = max(0.0, min(min(W, H) * 0.85, d))


def on_release(e):
    if not state["dragging"]:
        return
    state["dragging"] = False
    if state["peel"] < min(W, H) * 0.35:
        return
    if state["phase"] == "peel":
        trigger_first_scare()
    elif state["phase"] == "peel2":
        trigger_jumpscare()


def trigger_first_scare():
    state["phase"] = "scare1"
    state["show_face"] = True
    play_sfx("growl")
    set_frame(compose_peel_frame(state["peel"], True))
    peel_win.after(800, finish_first_scare)


def finish_first_scare():
    try:
        peel_win.destroy()
    except Exception:
        pass
    messagebox.showinfo("Внимание", "Больше никогда не отгибай обои.")
    open_peel(first=False)


# ---------------------------------------------------------------------------
# Длинная цепочка хоррора
# ---------------------------------------------------------------------------

def trigger_jumpscare():
    """Скример №1."""
    state["phase"] = "jumpscare"
    stop_music()
    play_sfx("screech")
    frame = Image.new("RGB", (W, H), (10, 0, 0))
    face = scary.resize((W, H))
    frame.paste(face, (0, 0), face)
    frame = Image.blend(frame, Image.new("RGB", (W, H), (120, 0, 0)), 0.15)
    set_frame(ImageTk.PhotoImage(frame))
    peel_win.after(900, glitch_stage)


def glitch_frame(base, i):
    img = base.copy()
    for _ in range(random.randint(5, 13)):
        y = random.randint(0, H - 1)
        h = random.randint(2, 45)
        shift = random.randint(-W // 8, W // 8)
        strip = img.crop((0, y, W, y + h))
        img.paste(strip, (shift, y))
        if random.random() < 0.35:
            img.paste(ImageOps.invert(strip), (shift, y))
    dx = random.randint(-14, 14)
    r, g, b = img.split()
    img = Image.merge("RGB", (ImageChops.offset(r, dx, 0),
                              g,
                              ImageChops.offset(b, -dx, 0)))
    if i % 4 == 0:
        img = Image.blend(img, Image.new("RGB", (W, H), (255, 0, 0)), 0.18)
    return img


def glitch_stage():
    if state["cancelled"]:
        return
    state["phase"] = "glitch"
    play_sfx("growl")
    glitch_tick(0)


def glitch_tick(i):
    if state["phase"] != "glitch" or state["cancelled"]:
        return
    set_frame(ImageTk.PhotoImage(glitch_frame(wallpaper, i)))
    if i < 26:
        peel_win.after(85, lambda: glitch_tick(i + 1))
    else:
        peel_win.after(200, bsod_stage)


def bsod_stage():
    if state["cancelled"]:
        return
    state["phase"] = "bsod"
    play_sfx("boom")
    img = Image.new("RGB", (W, H), (0, 0, 150))
    d = ImageDraw.Draw(img)
    d.rectangle([0, int(H * 0.27), W, int(H * 0.58)], fill=(0, 0, 195))
    big_text(img, "A PROBLEM HAS BEEN DETECTED", int(H * 0.30), width=900)
    big_text(img, "WALLPAPER_CORNER_PEEL_ATTEMPT", int(H * 0.43), width=900)
    d.text((int(W * 0.06), int(H * 0.64)),
           "Your computer was not instructed to peel the wallpaper.",
           fill=(255, 255, 255))
    d.text((int(W * 0.06), int(H * 0.70)),
           "Collecting error information... 100%", fill=(255, 255, 255))
    set_frame(ImageTk.PhotoImage(img))
    peel_win.after(3800, jumpscare2)


def jumpscare2():
    if state["cancelled"]:
        return
    state["phase"] = "js2"
    play_sfx("screech")
    face = faces[1].resize((W, H))
    frame = Image.new("RGB", (W, H), (0, 0, 0))
    frame.paste(face, (0, 0), face)
    set_frame(ImageTk.PhotoImage(frame))
    peel_win.after(650, strobe_stage)


def strobe_stage():
    if state["cancelled"]:
        return
    state["phase"] = "strobe"
    play_sfx("strobe")
    strobe_tick(0)


def strobe_tick(i):
    if state["phase"] != "strobe" or state["cancelled"]:
        return
    if i % 2 == 0:
        img = Image.new("RGB", (W, H), (255, 255, 255))
        d = ImageDraw.Draw(img)
        d.rectangle([0, int(H * 0.45), W, int(H * 0.55)], fill=(0, 0, 0))
    else:
        img = Image.new("RGB", (W, H), (0, 0, 0))
        face = faces[i % len(faces)]
        img.paste(face, ((W - face.width) // 2, (H - face.height) // 2), face)
    set_frame(ImageTk.PhotoImage(img))
    if i < 18:
        peel_win.after(72, lambda: strobe_tick(i + 1))
    else:
        peel_win.after(300, final_message)


def final_message():
    if state["cancelled"]:
        return
    state["phase"] = "final"
    img = Image.blend(wallpaper.copy(), Image.new("RGB", (W, H), (70, 0, 0)), 0.45)
    big_text(img, "YOU SHOULD NOT HAVE PEELED", int(H * 0.42),
             tone=(180, 0, 0), width=900, height=120)
    d = ImageDraw.Draw(img)
    d.text((int(W * 0.1), int(H * 0.60)),
           "It is too late. Look at the corner.", fill=(255, 220, 220))
    set_frame(ImageTk.PhotoImage(img))
    peel_win.after(2800, show_broken_screen)


# ---------------------------------------------------------------------------
# Разбитый экран + перезагрузка
# ---------------------------------------------------------------------------

def make_broken_image():
    img = Image.new("RGB", (W, H), (255, 0, 255))
    d = ImageDraw.Draw(img)
    for _ in range(random.randint(8, 20)):
        y = random.randint(0, H)
        hh = random.randint(1, 6)
        d.rectangle([0, y, W, y + hh],
                    fill=random.choice([(235, 235, 240), (90, 90, 100),
                                        (190, 20, 20), (20, 170, 210)]))
    for _ in range(random.randint(3, 9)):
        x = random.randint(0, W)
        ww = random.randint(1, 4)
        d.rectangle([x, 0, x + ww, H],
                    fill=random.choice([(210, 210, 220), (60, 60, 70)]))
    for _ in range(random.randint(12, 28)):
        cx, cy = random.randint(0, W), random.randint(0, H)
        rx = random.randint(8, 65)
        ry = int(rx * random.uniform(0.25, 1.0))
        d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(0, 0, 0))

    cx = random.randint(W // 5, W * 4 // 5)
    cy = random.randint(H // 5, H * 4 // 5)
    for _ in range(random.randint(6, 11)):
        ang = random.uniform(0, 2 * math.pi)
        x, y = float(cx), float(cy)
        pts = []
        for _ in range(random.randint(8, 18)):
            ang += random.uniform(-0.38, 0.38)
            step = random.randint(14, 46)
            x += math.cos(ang) * step
            y += math.sin(ang) * step
            pts.append((x, y))
        d.line(pts, fill=(0, 0, 0), width=4)
        d.line(pts, fill=(225, 225, 235), width=1)
    for r in range(18, 150, 22):
        d.ellipse([cx - r, cy - r, cx + r, cy + r],
                  outline=(205, 205, 215), width=1)
    return ImageTk.PhotoImage(img)


def show_broken_screen():
    global broken_win, button_win, cd_var
    if state["cancelled"]:
        return
    state["phase"] = "broken"
    try:
        peel_win.destroy()
    except Exception:
        pass

    broken_win = tk.Toplevel(root)
    wm_attr(broken_win, "-fullscreen", True, "-topmost", True,
            "-transparentcolor", "magenta", "-alpha", 0.92)
    broken_win.overrideredirect(True)
    broken_win.configure(bg="magenta")
    ph = make_broken_image()
    lab = tk.Label(broken_win, image=ph, bd=0)
    lab.pack(fill="both", expand=True)
    lab.image = ph
    broken_win.after(80, lambda: make_clickthrough(broken_win))

    button_win = tk.Toplevel(root)
    button_win.geometry("196x64+%d+8" % (W - 206))
    wm_attr(button_win, "-topmost", True, "-alpha", 0.30,
            "-transparentcolor", "magenta")
    button_win.overrideredirect(True)
    bimg = Image.new("RGB", (196, 64), (255, 0, 255))
    bd = ImageDraw.Draw(bimg)
    bd.ellipse([152, 4, 188, 40], outline=(215, 215, 220), width=2)
    bd.ellipse([166, 18, 174, 26], fill=(175, 175, 180))
    bph = ImageTk.PhotoImage(bimg)
    blab = tk.Label(button_win, image=bph, bd=0)
    blab.pack()
    blab.image = bph

    cd_var = tk.StringVar(value="Перезапуск...")
    ctl = tk.Label(button_win, textvariable=cd_var, bg="magenta",
                   fg="#bbbbbb", font=("Arial", 7), justify="left")
    ctl.pack()

    button_win.bind("<Double-Button-1>", lambda e: restore())
    button_win.bind("<Escape>", lambda e: restore())
    button_win.focus_force()
    countdown(12)


def countdown(n):
    if state["cancelled"] or state["phase"] == "done":
        return
    if n <= 0:
        reboot_now()
        return
    try:
        cd_var.set("Рестарт через %d c\nдвойной клик — отмена" % n)
    except Exception:
        pass
    try:
        button_win.after(1000, lambda: countdown(n - 1))
    except Exception:
        pass


def reboot_now():
    state["phase"] = "done"
    try:
        subprocess.call(["shutdown", "/r", "/t", "3"])
    except Exception:
        pass
    try:
        root.quit()
    except Exception:
        pass


def restore():
    state["cancelled"] = True
    state["phase"] = "done"
    stop_music()
    stop_all_sounds()
    for win in (broken_win, button_win, peel_win):
        try:
            if win is not None:
                win.destroy()
        except Exception:
            pass
    try:
        root.quit()
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Точка входа
# ---------------------------------------------------------------------------

def main():
    global root, W, H, wallpaper, scary, faces
    install_error_hook()
    root = tk.Tk()
    root.report_callback_exception = lambda exc, val, tb: sys.excepthook(
        type(val), val, tb)
    root.withdraw()
    W = root.winfo_screenwidth()
    H = root.winfo_screenheight()
    wallpaper = load_wallpaper(W, H)
    scary = make_scary_face(int(min(W, H) * 0.85))
    faces = [make_scary_face(int(min(W, H) * 0.95), v) for v in range(3)]

    path = filedialog.askopenfilename(
        title="Выберите музыку",
        filetypes=[("Аудио", ("*.mp3", "*.wav", "*.ogg", "*.m4a", "*.flac")),
                   ("Все файлы", "*.*")])
    if not path:
        root.destroy()
        return

    if not messagebox.askyesno("Подтверждение", "Вы уверены?"):
        root.destroy()
        return

    play_music(path)
    build_sfx()
    show_black_then_peel()
    root.mainloop()


if __name__ == "__main__":
    main()
