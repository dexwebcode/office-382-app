# -*- coding: utf-8 -*-
"""
Поток плиток на ОДНОМ tk.Canvas.

Раньше каждая плитка была отдельным виджетом (CTk-рамка + подписи): при прокрутке
Windows двигал и перерисовывал сотни окон по очереди - отсюда рябь и то, что
заголовки партий и плитки отставали друг от друга.
Здесь всё (заголовки партий, скруглённые плитки, текст) - элементы одного холста.
Прокрутка - один сдвиг картинки, перекладка по ширине - пересчёт координат.
"""

import tkinter as tk

import customtkinter

from ui_scale import px


def rounded_rect(canvas, x0, y0, x1, y1, r, **kw):
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
           x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
    return canvas.create_polygon(pts, smooth=True, **kw)


class TileFlow(customtkinter.CTkFrame):
    GAP = 6

    def __init__(self, master, app, tile_w, tile_h, width, title="Изделия"):
        super().__init__(master)
        self.app = app
        self.tw, self.th = px(tile_w), px(tile_h)
        self.bg = self._apply_appearance_mode(self.cget("fg_color"))
        customtkinter.CTkLabel(self, text=title, fg_color=("gray78", "gray23"),
                               corner_radius=6).pack(fill="x", padx=6, pady=(6, 4))
        body = tk.Frame(self, bg=self.bg)
        body.pack(fill="both", expand=True, padx=(6, 2), pady=(0, 6))
        self.canvas = tk.Canvas(body, bg=self.bg, highlightthickness=0, bd=0,
                                width=px(width), yscrollincrement=1)
        self.bar = customtkinter.CTkScrollbar(body, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.bar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.blocks = []          # [("head", batch_id, text) | ("tiles", batch_id, [item_id]) | ("more", text)]
        self.tiles = {}           # item_id -> {"color","lines","planned","border"}
        self.cols = 1
        self.canvas.bind("<Configure>", lambda e: self._on_width(e.width))
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.bind(seq, self._wheel)
        self.canvas.bind("<Button-1>", lambda e: self._click(e, None))
        self.canvas.bind("<Shift-Button-1>", lambda e: self._click(e, "shift"))
        self.canvas.bind("<Control-Button-1>", lambda e: self._click(e, "ctrl"))
        self.canvas.bind("<Double-Button-1>", self._double)
        self.canvas.bind("<Button-3>", self._menu)
        self.canvas.bind("<Motion>", self._hover)
        # колесо над любым местом панели
        self.bind("<Enter>", lambda _e: self.canvas.bind_all("<MouseWheel>", self._wheel))
        self.bind("<Leave>", lambda _e: self.canvas.unbind_all("<MouseWheel>"))

    # ------------------------------------------------------------- наполнение
    def clear(self):
        self.blocks, self.tiles = [], {}
        self.canvas.delete("all")

    def add_header(self, batch_id, text):
        self.blocks.append(("head", batch_id, text))

    def add_tiles(self, batch_id, specs):
        """specs: [(item_id, color, lines, planned, border)]; lines: [(text, font, fg)]."""
        ids = []
        for item_id, color, lines, planned, border in specs:
            self.tiles[item_id] = {"color": color, "lines": lines, "planned": planned,
                                   "border": border}
            ids.append(item_id)
        self.blocks.append(("tiles", batch_id, ids))

    def add_note(self, text):
        self.blocks.append(("note", None, text))

    # ----------------------------------------------------------- раскладка
    def _on_width(self, width):
        cols = max(1, min(6, (width + self.GAP) // (self.tw + self.GAP)))
        if cols != self.cols:
            self.cols = cols
            self.layout()

    def set_width(self, width):
        self.canvas.configure(width=px(width))

    def layout(self):
        c = self.canvas
        top = c.canvasy(0)
        c.delete("all")
        y = px(4)
        font_head = self.app.tk_font_b
        lh = font_head.metrics("linespace")
        for kind, batch_id, data in self.blocks:
            if kind == "head":
                y += px(10)
                c.create_text(px(4), y, text=data, anchor="nw", font=font_head,
                              fill=self._text_color(), tags=("head", f"b{batch_id}"))
                y += lh + px(4)
            elif kind == "note":
                c.create_text(px(4), y + px(10), text=data, anchor="nw", font=self.app.tk_font_s,
                              fill=self._text_color())
                y += lh + px(20)
            else:
                for k, item_id in enumerate(data):
                    r, col = divmod(k, self.cols)
                    x0 = col * (self.tw + self.GAP)
                    y0 = y + r * (self.th + self.GAP)
                    self._draw_tile(item_id, x0, y0)
                rows = (len(data) + self.cols - 1) // self.cols
                y += rows * (self.th + self.GAP)
        c.configure(scrollregion=(0, 0, self.cols * (self.tw + self.GAP), y + px(10)))
        c.yview_moveto(top / max(1, y + px(10)))

    def _text_color(self):
        return "#DCE4EE" if customtkinter.get_appearance_mode() == "Dark" else "#1A1A1A"

    def _draw_tile(self, item_id, x0, y0):
        t = self.tiles[item_id]
        c, tag = self.canvas, f"t{item_id}"
        bcol, bw = t["border"]
        t["xy"] = (x0, y0)
        rounded_rect(c, x0 + 1, y0 + 1, x0 + self.tw - 1, y0 + self.th - 1, px(10),
                     fill=t["color"], outline=bcol, width=bw, tags=(tag, "tile", f"{tag}b"))
        ty = y0 + px(7)
        for k, (text, font, fg) in enumerate(t["lines"][:5]):
            c.create_text(x0 + px(8), ty, text=text, anchor="nw", font=font, fill=fg,
                          tags=(tag, "tile"))
            ty += font.metrics("linespace") + (px(1) if k == 0 else 0)

    # ---------------------------------------------------- точечные изменения
    def set_border(self, item_id, color, width):
        t = self.tiles.get(item_id)
        if t is None:
            return
        t["border"] = (color, width)
        self.canvas.itemconfigure(f"t{item_id}b", outline=color, width=width)

    def update_tile(self, item_id, color, lines, planned, border):
        t = self.tiles.get(item_id)
        if t is None or "xy" not in t:
            return
        t.update(color=color, lines=lines, planned=planned, border=border)
        self.canvas.delete(f"t{item_id}")
        self._draw_tile(item_id, *t["xy"])

    def see(self, item_id):
        t = self.tiles.get(item_id)
        if not t or "xy" not in t:
            return
        region = self.canvas.cget("scrollregion").split()
        total = float(region[3]) if len(region) == 4 else 1
        y = t["xy"][1]
        view_top, view_bot = self.canvas.canvasy(0), self.canvas.canvasy(self.canvas.winfo_height())
        if y < view_top or y + self.th > view_bot:
            self.canvas.yview_moveto(max(0, y - px(40)) / total)

    # -------------------------------------------------------------- события
    def _item_at(self, event):
        x, y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        for obj in reversed(self.canvas.find_overlapping(x, y, x, y)):
            for tag in self.canvas.gettags(obj):
                if tag.startswith("t") and tag[1:].isdigit():
                    return int(tag[1:])
        return None

    def _batch_at(self, event):
        y = self.canvas.canvasy(event.y)
        best = None
        for obj in self.canvas.find_withtag("head"):
            if self.canvas.coords(obj)[1] <= y:
                best = obj
        if best is None:
            return None
        tag = next(t for t in self.canvas.gettags(best) if t.startswith("b"))
        return int(tag[1:])

    def _wheel(self, event):
        if getattr(event, "num", None) == 4:
            step = -60
        elif getattr(event, "num", None) == 5:
            step = 60
        else:
            step = -int(event.delta / 120 * 60) if abs(event.delta) >= 120 else -event.delta
        self.canvas.yview_scroll(step, "units")
        return "break"

    def _click(self, event, mode):
        item_id = self._item_at(event)
        if item_id is not None:
            self.app._tile_click(item_id, mode)

    def _double(self, event):
        item_id = self._item_at(event)
        if item_id is not None:
            import dialogs
            dialogs.InfoWindow(self.app, item_id)

    def _menu(self, event):
        item_id = self._item_at(event)
        if item_id is not None:
            self.app._tile_menu(event, item_id, self.tiles[item_id]["planned"])
        else:
            self.app._area_menu(event, self._batch_at(event))

    def _hover(self, event):
        self.canvas.configure(cursor="hand2" if self._item_at(event) is not None else "")
