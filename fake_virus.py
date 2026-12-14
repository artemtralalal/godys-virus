# -*- coding: utf-8 -*-
"""
ФЕЙКОВЫЙ «ВИРУС» — хоррор-прикол для Windows.

Важно: это НЕ вирус. Программа ничего не заражает, не крадёт данные,
не меняет системные файлы и не запускается сама. Все эффекты рисуются
поверх экрана обычным окном. Всё снимается кнопкой в правом верхнем
углу (двойной клик) или простой перезагрузкой компьютера.

Сценарий:
  1. Окно выбора музыки -> подтверждение "Вы уверены?".
  2. Экран чернеет на 2 секунды.
  3. Появляются «обои» с отгибаемым верхним правым углом.
  4. Тянешь угол -> под ним «матрица», на полпути — страшное лицо.
  5. Обои резко задёргиваются -> "Больше никогда не отгибай обои".
  6. Отгибаешь ещё раз -> скример + разбитый экран со случайными
     трещинами, полосами и чёрными пятнами (можно пользоваться ПК).
  7. Двойной клик по еле заметной кнопке в правом верхнем углу —
     всё убирается и программа выключается.
"""

import os
import sys
import math
import random
import ctypes
import traceback
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import Image, ImageDraw, ImageTk

# --- глобалы ---
root = None
W = H = 0
wallpaper = None       # картинка текущих обоев,Scaling под экран
scary = None           # сгенерированное страшное лицо (RGBA)
pygame_ok = False

state = {
    "peel": 0.0,
    "dragging": False,
    "phase": "idle",   # idle | peel | peel2 | scare1 | jumpscare | broken
    "show_face": False,
}

label = None
peel_win = None
broken_win = None
button_win = None


# ---------------------------------------------------------------------------
# Вспомогательное
# ---------------------------------------------------------------------------

def wm_attr(win, *args):
    """Надёжно ставим атрибуты окна: обходим разницу в сигнатурах
    tkinter.Wm.attributes между версиями Python (*args / **kw)."""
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
    """Достаём текущие обои Windows через SystemParametersInfo."""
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


def make_scary_face(size):
    """Рисуем страшное лицо: тёмное, с красными светящимися глазами."""
    s = int(size)
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # череп / лицо
    d.ellipse([s * 0.10, s * 0.06, s * 0.90, s * 0.99], fill=(7, 7, 10, 255))
    d.ellipse([s * 0.18, s * 0.16, s * 0.82, s * 0.94], fill=(13, 12, 16, 255))

    # глаза с свечением
    for cx, cy in ((s * 0.34, s * 0.41), (s * 0.66, s * 0.41)):
        for r, a in ((s * 0.16, 30), (s * 0.11, 70), (s * 0.07, 150),
                     (s * 0.045, 225)):
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 18, 18, a))
        d.ellipse([cx - s * 0.014, cy - s * 0.014,
                   cx + s * 0.014, cy + s * 0.014], fill=(0, 0, 0, 255))
        # «кровоточащие» полосы под глазами
        d.line([cx - s * 0.05, cy + s * 0.07, cx + s * 0.04, cy + s * 0.12],
               fill=(150, 0, 0, 160), width=max(1, int(s * 0.012)))

    # рот с зубами
    d.polygon([(s * 0.30, s * 0.72), (s * 0.70, s * 0.72),
               (s * 0.60, s * 0.88), (s * 0.40, s * 0.88)],
              fill=(28, 0, 0, 255))
    for i in range(6):
        x = s * 0.35 + i * s * 0.052
        d.rectangle([x, s * 0.72, x + s * 0.022, s * 0.765],
                    fill=(190, 190, 195, 255))
        d.rectangle([x, s * 0.835, x + s * 0.022, s * 0.875],
                    fill=(150, 150, 155, 255))

    # царапины / «вены»
    for _ in range(34):
        x1 = random.uniform(s * 0.18, s * 0.82)
        y1 = random.uniform(s * 0.18, s * 0.92)
        x2 = x1 + random.uniform(-s * 0.09, s * 0.09)
        y2 = y1 + random.uniform(-s * 0.09, s * 0.09)
        d.line([x1, y1, x2, y2], fill=(70, 0, 0, 130),
               width=max(1, int(s * 0.004)))
    return img


def make_matrix(w, h):
    """Зелёная «матрица» — дешёвый анимированный кадр."""
    sw, sh = max(1, w // 4), max(1, h // 4)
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
    """Делаем окно прозрачным для кликов (чтобы ПК работал под ним)."""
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
            get = user32.GetWindowLongPtrW
            put = user32.SetWindowLongPtrW
            get.restype = ctypes.c_void_p
            put.restype = ctypes.c_void_p
        else:
            get = user32.GetWindowLongW
            put = user32.SetWindowLongW
            get.restype = ctypes.c_long
            put.restype = ctypes.c_long
        get.argtypes = [ctypes.c_void_p, ctypes.c_int]
        put.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]

        style = get(hwnd, GWL_EXSTYLE)
        put(hwnd, GWL_EXSTYLE,
            style | WS_EX_LAYERED | WS_EX_TRANSPARENT)

        # применяем изменённый стиль
        user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                        ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int,
                                        ctypes.c_uint]
        user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0,
                            0x0001 | 0x0002 | 0x0004 | 0x0020)
    except Exception:
        pass


def play_music(path):
    global pygame_ok
    try:
        import pygame
        pygame.mixer.init()
        pygame.mixer.music.load(path)
        pygame.mixer.music.play(-1)
        pygame_ok = True
    except Exception as exc:
        print("Не удалось включить музыку:", exc)


def stop_music():
    if pygame_ok:
        try:
            import pygame
            pygame.mixer.music.stop()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Экран 1: чёрный
# ---------------------------------------------------------------------------

def show_black_then_peel():
    black = tk.Toplevel(root)
    wm_attr(black, "-fullscreen", True, "-topmost", True)
    black.configure(bg="black")
    black.lift()
    black.after(2000, lambda: (black.destroy(), open_peel(first=True)))


# ---------------------------------------------------------------------------
# Экран 2: отгибающиеся обои
# ---------------------------------------------------------------------------

def compose_peel_frame(d, show_face):
    base = wallpaper.copy()
    d = int(max(0, float(d)))

    if d > 2:
        # что под обои — матрица
        matrix = make_matrix(W, H)
        mask = Image.new("L", (W, H), 0)
        md = ImageDraw.Draw(mask)
        md.polygon([(W, 0), (W - d, 0), (W, d)], fill=255)
        base.paste(matrix, (0, 0), mask)

        # тень и «тыльная сторона» обоев (клапан)
        fd = ImageDraw.Draw(base)
        shadow = [(W - d + 5, 5), (W + 5, d + 5), (W - d + 5, d + 5)]
        fd.polygon(shadow, fill=(0, 0, 0))
        flap = [(W - d, 0), (W, d), (W - d, d)]
        fd.polygon(flap, fill=(26, 26, 31))
        fd.line([(W - d, 0), (W, d), (W - d, d), (W - d, 0)],
                fill=(78, 78, 88), width=2)

        if show_face:
            fs = min(int(d * 1.25), min(W, H))
            face = scary.resize((fs, fs))
            cx, cy = W - d * 0.55, d * 0.55
            base.paste(face, (int(cx - fs / 2), int(cy - fs / 2)), face)

    return ImageTk.PhotoImage(base)


def tick():
    global label
    if state["phase"] not in ("peel", "peel2"):
        return
    img = compose_peel_frame(state["peel"], state["show_face"])
    label.configure(image=img)
    label.image = img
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
    threshold = min(W, H) * 0.35
    if state["peel"] < threshold:
        return
    if state["phase"] == "peel":
        trigger_first_scare()
    elif state["phase"] == "peel2":
        trigger_jumpscare()


def trigger_first_scare():
    state["phase"] = "scare1"
    state["show_face"] = True
    img = compose_peel_frame(state["peel"], True)
    label.configure(image=img)
    label.image = img
    peel_win.after(750, finish_first_scare)


def finish_first_scare():
    try:
        peel_win.destroy()
    except Exception:
        pass
    messagebox.showinfo("Внимание", "Больше никогда не отгибай обои.")
    open_peel(first=False)


# ---------------------------------------------------------------------------
# Экран 3: скример и разбитый экран
# ---------------------------------------------------------------------------

def trigger_jumpscare():
    state["phase"] = "jumpscare"
    try:
        peel_win.destroy()
    except Exception:
        pass

    j = tk.Toplevel(root)
    wm_attr(j, "-fullscreen", True, "-topmost", True)
    j.configure(bg="black")
    face = scary.resize((W, H))
    frame = Image.new("RGB", (W, H), (0, 0, 0))
    frame.paste(face, (0, 0), face)
    ph = ImageTk.PhotoImage(frame)
    lab = tk.Label(j, image=ph, bd=0)
    lab.pack()
    lab.image = ph
    j.lift()
    j.after(850, lambda: (j.destroy(), show_broken_screen()))


def make_broken_image():
    """Случайные трещины, полосы и чёрные пятна. Каждый запуск — новые."""
    img = Image.new("RGB", (W, H), (255, 0, 255))  # magenta = прозрачный ключ
    d = ImageDraw.Draw(img)

    # горизонтальные «полосы»
    for _ in range(random.randint(8, 20)):
        y = random.randint(0, H)
        hh = random.randint(1, 6)
        col = random.choice([(235, 235, 240), (90, 90, 100),
                             (190, 20, 20), (20, 170, 210),
                             (120, 120, 130)])
        d.rectangle([0, y, W, y + hh], fill=col)

    # вертикальные полосы
    for _ in range(random.randint(3, 9)):
        x = random.randint(0, W)
        ww = random.randint(1, 4)
        d.rectangle([x, 0, x + ww, H],
                    fill=random.choice([(210, 210, 220), (60, 60, 70),
                                        (0, 160, 200)]))

    # чёрные пятна
    for _ in range(random.randint(12, 28)):
        cx, cy = random.randint(0, W), random.randint(0, H)
        rx = random.randint(8, 65)
        ry = int(rx * random.uniform(0.25, 1.0))
        d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(0, 0, 0))

    # трещины из случайной точки удара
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

    # концентрические «кольца» удара
    for r in range(18, 150, 22):
        d.ellipse([cx - r, cy - r, cx + r, cy + r],
                  outline=(205, 205, 215), width=1)
    return ImageTk.PhotoImage(img)


def show_broken_screen():
    global broken_win, button_win
    state["phase"] = "broken"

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

    # еле заметная кнопка восстановления в правом верхнем углу
    button_win = tk.Toplevel(root)
    button_win.geometry("48x48+%d+10" % (W - 62))
    wm_attr(button_win, "-topmost", True, "-alpha", 0.24,
            "-transparentcolor", "magenta")
    button_win.overrideredirect(True)
    bimg = Image.new("RGB", (48, 48), (255, 0, 255))
    bd = ImageDraw.Draw(bimg)
    bd.ellipse([5, 5, 43, 43], outline=(210, 210, 215), width=2)
    bd.ellipse([19, 19, 29, 29], fill=(170, 170, 175))
    bph = ImageTk.PhotoImage(bimg)
    blab = tk.Label(button_win, image=bph, bd=0)
    blab.pack()
    blab.image = bph

    button_win.bind("<Double-Button-1>", lambda e: restore())
    button_win.bind("<Escape>", lambda e: restore())
    button_win.focus_force()


def restore():
    stop_music()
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
    global root, W, H, wallpaper, scary
    install_error_hook()
    root = tk.Tk()
    root.report_callback_exception = lambda exc, val, tb: sys.excepthook(
        type(val), val, tb)
    root.withdraw()
    W = root.winfo_screenwidth()
    H = root.winfo_screenheight()
    wallpaper = load_wallpaper(W, H)
    scary = make_scary_face(int(min(W, H) * 0.85))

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
    show_black_then_peel()
    root.mainloop()


if __name__ == "__main__":
    main()
