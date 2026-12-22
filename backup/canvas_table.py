# -*- coding: utf-8 -*-
"""
Таблица на холсте (вариант 3, тест): скруглённые углы, плавная отрисовка.

ttk.Treeview всегда прямоугольный. Здесь заголовок и строки рисуются на двух
tk.Canvas (заголовок закреплён, строки листаются), поэтому углы - настоящие
скругления, а прокрутка - один сдвиг картинки.

Повторяет ту часть интерфейса Treeview / EditableTabel, которой пользуется
ItemTabs и PlanBar: insert, set, item, selection*, see, exists, get_children,
tag_configure, lock_cells, _is_locked, identify_row/column, _col_index,
on_cell_saved, <<TreeviewSelect>>.

Правка: щелчок выделяет строку (Ctrl / Shift - несколько), щелчок по уже
выделенной строке или двойной щелчок открывают редактор ячейки:
дата - календарь, варианты - выпадающий список, остальное - поле ввода
(Enter / Tab - сохранить, Esc - отмена).

Прежний вариант (Treeview в скруглённой рамке) - backup/frame_table/.
"""

import tkinter as tk
import tkinter.font as tkfont

import customtkinter

from ui_scale import px


def _hex(widget, color):
    r, g, b = (v // 257 for v in widget.winfo_rgb(color))
    return f"#{r:02x}{g:02x}{b:02x}"


def _round_poly(x0, y0, x1, y1, r, top=True, bottom=True):
    """Точки многоугольника со скруглёнными верхними и/или нижними углами
    (для create_polygon(..., smooth=True): прямые углы задаются тройкой точек)."""
    rt, rb = (r if top else 0), (r if bottom else 0)
    pts = []
    pts += [x0 + rt, y0, x1 - rt, y0] if rt else [x0, y0, x0, y0, x1, y0, x1, y0]
    pts += [x1, y0, x1, y0 + rt] if rt else []
    pts += [x1, y1 - rb, x1, y1, x1 - rb, y1] if rb else [x1, y1, x1, y1, x1, y1]
    pts += [x0 + rb, y1, x0, y1, x0, y1 - rb] if rb else [x0, y1, x0, y1, x0, y1]
    pts += [x0, y0 + rt, x0, y0] if rt else [x0, y0]
    return pts


class CanvasTable(tk.Frame):
    HEAD_BG = "#B0C4DE"               # lightsteelblue

    def __init__(self, master, columns, combobox_fields_list=(), combo_values_list=(),
                 cols_not_to_modify=(), text_columns=(), date_cols=None, height=None,
                 font_size=15, head_size=14, row_h=30, radius=14, fit_rows=False, edit_on_click=False, **_kw):
        bg = self._outer(master)
        super().__init__(master, bg=bg, bd=0, highlightthickness=0)
        self.outer_bg = bg
        self.columns = list(columns)
        self.headings = list(columns)
        self.date_cols = date_cols or {}
        self.locked_cols = set(cols_not_to_modify)
        self.cell_locks = {}
        self.combo = {}
        for (r, c), vals in zip(combobox_fields_list, combo_values_list):
            self.combo[(r, c)] = list(vals)
        self.font = tkfont.Font(family="Recoleta", size=-px(font_size))
        self.font_head = tkfont.Font(family="Recoleta", size=-px(head_size), weight="bold")
        self.font_bold = tkfont.Font(family="Recoleta", size=-px(font_size), weight="bold")
        self.row_h, self.head_h, self.r = px(row_h), px(row_h), px(radius)
        self.rows = []                     # iid по порядку
        self.data = {}                     # iid -> {"values": [...], "tags": (...)}
        self.tags = {}                     # tag -> {"background", "foreground", "font"}
        self.sel = []
        self.anchor = None
        self.widths = []
        self.on_cell_saved = None
        self.on_context = None
        self.fit_rows = fit_rows
        self.edit_on_click = edit_on_click     # одна строка (план): щелчок сразу правит
        self._next = 0
        self._editor = None
        self._job = None

        self.head = tk.Canvas(self, height=self.head_h, bg=bg, highlightthickness=0, bd=0)
        self.body = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.xs = customtkinter.CTkScrollbar(self, orientation="horizontal", command=self._xview)
        self.head.pack(side="top", fill="x")
        self.body.pack(side="top", fill="both", expand=True)
        if height:
            self.body.configure(height=height * self.row_h + 2)
        self.body.bind("<Configure>", lambda _e: self._schedule())
        self.body.bind("<Button-1>", self._click)
        self.body.bind("<Shift-Button-1>", lambda e: self._click(e, "shift"))
        self.body.bind("<Control-Button-1>", lambda e: self._click(e, "ctrl"))
        self.body.bind("<Double-Button-1>", self._double)
        self.body.bind("<Button-3>", self._context)
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.body.bind(seq, self._wheel)
        self.head.bind("<Motion>", self._head_motion)
        self.head.bind("<Button-1>", self._resize_start)
        self.head.bind("<B1-Motion>", self._resize_drag)
        self.head.bind("<ButtonRelease-1>", self._resize_end)
        self.head.bind("<Double-Button-1>", self._resize_reset)
        self._manual = None                # ширины, заданные мышью (иначе - авто по ширине)
        self._drag = None
        self.head.bind("<Leave>", lambda _e: self._tip_hide())
        self._tip = None
        self.short = {}                    # заголовок -> показываемый текст

    @staticmethod
    def _outer(master):
        w = master
        while w is not None:
            try:
                c = w.cget("fg_color")
                if c != "transparent":
                    return _hex(master, w._apply_appearance_mode(c))
            except (tk.TclError, AttributeError, ValueError):
                try:
                    return _hex(master, w.cget("bg"))
                except tk.TclError:
                    pass
            w = w.master
        return "#FFFFFF"

    # ------------------------------------------------- интерфейс как у Treeview
    def insert(self, _parent, _index, values=(), tags=()):
        iid = f"R{self._next}"
        self._next += 1
        self.rows.append(iid)
        self.data[iid] = {"values": [str(v) for v in values], "tags": tuple(tags)}
        self._schedule()
        return iid

    def get_children(self, _item=""):
        return tuple(self.rows)

    def exists(self, iid):
        return iid in self.data

    def index(self, iid):
        return self.rows.index(iid)

    def item(self, iid, option=None, **kw):
        d = self.data[iid]
        if "values" in kw:
            d["values"] = [str(v) for v in kw["values"]]
        if "tags" in kw:
            d["tags"] = tuple(kw["tags"]) if not isinstance(kw["tags"], str) else (kw["tags"],)
        if kw:
            self._schedule()
            return None
        if option == "values":
            return tuple(d["values"])
        if option == "tags":
            return d["tags"]
        return {"values": tuple(d["values"]), "tags": d["tags"]}

    def set(self, iid, col, value=None):
        col = self._col(col)
        if value is None:
            return self.data[iid]["values"][col]
        self.data[iid]["values"][col] = str(value)
        self._schedule()
        return None

    def tag_configure(self, tag, option=None, **kw):
        t = self.tags.setdefault(tag, {})
        if option:
            return t.get(option, "")
        t.update(kw)
        self._schedule()
        return None

    def selection(self):
        return tuple(self.sel)

    def selection_set(self, items):
        items = [items] if isinstance(items, str) else list(items)
        self.sel = [i for i in items if i in self.data]
        if self.sel:
            self.anchor = self.sel[-1]
        self._schedule()
        self.event_generate("<<TreeviewSelect>>")

    def selection_add(self, items):
        items = [items] if isinstance(items, str) else list(items)
        self.selection_set(self.sel + [i for i in items if i not in self.sel])

    def see(self, iid):
        if iid not in self.data:
            return
        y = self.rows.index(iid) * self.row_h
        top, h = self.body.canvasy(0), self.body.winfo_height()
        total = max(1, len(self.rows) * self.row_h)
        if y < top or y + self.row_h > top + h:
            self.body.yview_moveto(max(0, y - self.row_h) / total)

    def lock_cells(self, iid, cols):
        self.cell_locks.setdefault(iid, set()).update(cols)

    def _is_locked(self, col, iid=None):
        return col in self.locked_cols or (iid is not None and col in self.cell_locks.get(iid, ()))

    def _col(self, col):
        if isinstance(col, int):
            return col
        if isinstance(col, str) and col.startswith("#"):
            return int(col[1:]) - 1
        return self.columns.index(col)

    @staticmethod
    def _col_index(column_id):
        return int(column_id[1:]) - 1 if column_id else None

    def identify_row(self, y):
        k = int(self.body.canvasy(y) // self.row_h)
        return self.rows[k] if 0 <= k < len(self.rows) else ""

    def identify_column(self, x):
        cx, acc = self.body.canvasx(x), 0
        for k, w in enumerate(self.widths):
            acc += w
            if cx < acc:
                return f"#{k + 1}"
        return ""

    def _mark_selection(self):
        self._schedule()

    def heading(self, col, text=None):
        if text is not None:
            self.short[col] = text
            self._schedule()
        return self.short.get(col, col)

    def get_click_info(self, *_a):
        """Совместимость с PlanBar: закрыть открытый редактор с сохранением."""
        self._commit()

    # ------------------------------------------------------- ширина колонок
    def measure(self, shown=None):
        """Базовые и минимальные ширины по заголовку и значениям."""
        shown = shown or {}
        self.short.update(shown)
        base, mins = [], []
        for k, h in enumerate(self.columns):
            text = self.short.get(h, h)
            hw = self.font_head.measure(text) + px(16)
            cw = max([self.font.measure(self.data[i]["values"][k]) for i in self.rows] or [0])
            cw = min(cw * 1.1, px(230)) + px(16)
            base.append(max(hw, cw, px(56)))
            mins.append(hw)
        for k in range(min(2, len(base))):          # номер и статус не сжимаются
            mins[k] = base[k]
        self._base, self._mins = base, mins
        self._schedule()

    def _fit(self, avail):
        if self._manual and len(self._manual) == len(self.columns):
            self.widths = list(self._manual)
            need = sum(self.widths) > avail + 1
            if need and not self.xs.winfo_ismapped():
                self.xs.pack(side="bottom", fill="x", before=self.head, pady=(px(4), 0))
            elif not need and self.xs.winfo_ismapped():
                self.xs.pack_forget()
            return
        base = getattr(self, "_base", None) or [px(100)] * len(self.columns)
        mins = getattr(self, "_mins", None) or base
        total, floor = sum(base), sum(mins)
        if avail >= total:
            self.widths = [w * avail / total for w in base]
        elif avail > floor:
            k = (avail - floor) / max(1, total - floor)
            self.widths = [m + (w - m) * k for w, m in zip(base, mins)]
        else:
            self.widths = list(mins)
        need = sum(self.widths) > avail + 1
        if need and not self.xs.winfo_ismapped():
            self.xs.pack(side="bottom", fill="x", before=self.head, pady=(px(4), 0))
        elif not need and self.xs.winfo_ismapped():
            self.xs.pack_forget()

    # ------------------------------------------------------------- отрисовка
    def _schedule(self):
        if self._job is None:
            self._job = self.after_idle(self._draw)

    def _cell_style(self, iid):
        bg, fg, font = "#FFFFFF", "black", self.font
        for tag in self.data[iid]["tags"]:
            t = self.tags.get(tag, {})
            bg = t.get("background", bg)
            fg = t.get("foreground", fg)
        if iid in self.sel and not self.edit_on_click:
            for tag in self.data[iid]["tags"]:
                st = self.tags.get("sel_" + tag[3:], {}) if tag.startswith("st_") else {}
                if st:
                    bg = st.get("background", bg)
                    font = self.font_bold
                    break
            else:
                font = self.font_bold
        return bg, fg, font

    def _draw(self):
        self._job = None
        if not self.winfo_exists():
            return
        w = max(1, self.body.winfo_width())
        self._fit(w)
        total_w = max(w, int(sum(self.widths)))
        r = self.r
        # ---- заголовок: скругление сверху
        h = self.head
        h.delete("all")
        h.create_polygon(_round_poly(0, 0, total_w, self.head_h, r, top=True, bottom=False),
                         smooth=True, fill=self.HEAD_BG, outline=self.HEAD_BG)
        x = 0
        for k, col in enumerate(self.columns):
            cw = self.widths[k]
            h.create_text(x + cw / 2, self.head_h / 2, text=self.short.get(col, col),
                          font=self.font_head, fill="black")
            x += cw
        # вертикальные разделители колонок в заголовке - за них и тянуть
        x = 0
        for cw in self.widths[:-1]:
            x += cw
            h.create_line(x, px(6), x, self.head_h - px(4), fill="#7F95B3", width=max(1, px(1)))
        h.configure(scrollregion=(0, 0, total_w, self.head_h))
        # ---- строки: скругление снизу у последней
        b = self.body
        b.delete("all")
        n = len(self.rows)
        for k, iid in enumerate(self.rows):
            y0, y1 = k * self.row_h, (k + 1) * self.row_h
            bg, fg, font = self._cell_style(iid)
            last = k == n - 1
            if last:
                b.create_polygon(_round_poly(0, y0, total_w, y1, r, top=False, bottom=True),
                                 smooth=True, fill=bg, outline=bg)
            else:
                b.create_rectangle(0, y0, total_w, y1, fill=bg, outline=bg)
            x = 0
            for c, cw in enumerate(self.widths):
                text = self.data[iid]["values"][c] if c < len(self.data[iid]["values"]) else ""
                text = self._clip(text, font, cw - px(10))
                b.create_text(x + cw / 2, (y0 + y1) / 2, text=text, font=font, fill=fg)
                x += cw
        if n == 0:
            b.create_polygon(_round_poly(0, 0, total_w, r, r, top=False, bottom=True),
                             smooth=True, fill=self.HEAD_BG, outline=self.HEAD_BG)
        if n:                                   # тонкие линии колонок в строках
            x = 0
            for cw in self.widths[:-1]:
                x += cw
                b.create_line(x, 0, x, n * self.row_h - self.r / 2, fill="#9A9A9A")
        b.configure(scrollregion=(0, 0, total_w, max(n * self.row_h, b.winfo_height())))
        # заголовок и строки всегда сдвинуты одинаково (после перерисовки тоже)
        self.head.xview_moveto(b.xview()[0])
        if self.fit_rows:
            b.configure(height=max(1, n) * self.row_h)

    def _clip(self, text, font, width):
        if font.measure(text) <= width or width <= 0:
            return text
        while text and font.measure(text + "…") > width:
            text = text[:-1]
        return text + "…"

    # ------------------------------------------------------------ прокрутка
    def _xview(self, *args):
        self.head.xview(*args)
        self.body.xview(*args)
        lo, hi = self.body.xview()
        self.xs.set(lo, hi)

    def _wheel(self, event):
        if len(self.rows) * self.row_h <= self.body.winfo_height():
            return "break"
        step = -1 if (getattr(event, "num", 0) == 4 or getattr(event, "delta", 0) > 0) else 1
        self.body.yview_scroll(step * 2, "units")
        return "break"

    # -------------------------------------------------------------- события
    def _click(self, event, mode=None):
        self._commit()
        iid = self.identify_row(event.y)
        if not iid:
            return
        if mode == "ctrl":
            self.selection_set([i for i in self.sel if i != iid] if iid in self.sel
                               else self.sel + [iid])
        elif mode == "shift" and self.anchor in self.rows:
            a, b = self.rows.index(self.anchor), self.rows.index(iid)
            anchor = self.anchor
            self.selection_set(self.rows[min(a, b):max(a, b) + 1])
            self.anchor = anchor
        else:
            if self.edit_on_click or self.sel == [iid]:   # повторный щелчок - правка
                self._edit(iid, self._col_index(self.identify_column(event.x)))
            else:
                self.selection_set([iid])
        return "break"

    def _double(self, event):
        iid = self.identify_row(event.y)
        if iid:
            self._edit(iid, self._col_index(self.identify_column(event.x)))
        return "break"

    def _context(self, event):
        if self.on_context:
            self.on_context(event)

    # --------------------------------------------------------------- правка
    def _cell_box(self, iid, col):
        k = self.rows.index(iid)
        x0 = sum(self.widths[:col]) - self.body.canvasx(0)
        y0 = k * self.row_h - self.body.canvasy(0)
        return int(x0), int(y0), int(self.widths[col]), self.row_h

    def _edit(self, iid, col):
        if col is None or col >= len(self.columns) or self._is_locked(col, iid):
            return
        x, y, w, h = self._cell_box(iid, col)
        value = self.set(iid, col)
        if col in self.date_cols:
            from date_picker import DatePicker
            DatePicker(self.winfo_toplevel(), self.body.winfo_rootx() + x,
                       self.body.winfo_rooty() + y + h, value, self.date_cols[col],
                       lambda text, i=iid, c=col: self._save(i, c, text))
            return
        values = self.combo.get((self.rows.index(iid), col))
        if values:
            from item_table import CellList
            CellList(self, [str(v) for v in values], value, self.font,
                     self.body.winfo_rootx() + x, self.body.winfo_rooty() + y + h, w,
                     lambda v, i=iid, c=col: self._save(i, c, v), cell_h=h)
            return
        e = tk.Entry(self.body, font=self.font, justify="center", bd=0, bg="white", fg="black",
                     insertbackground="black", highlightthickness=2,
                     highlightcolor="#4F81BD", highlightbackground="#4F81BD")
        e.insert(0, value)
        e.select_range(0, tk.END)
        e.place(x=x, y=y, width=w, height=h)
        e.focus_set()
        self._editor = (e, iid, col)
        e.bind("<Return>", lambda _e: self._commit())
        e.bind("<KP_Enter>", lambda _e: self._commit())
        e.bind("<Tab>", lambda _e: self._commit(next_col=True))
        e.bind("<Escape>", lambda _e: self._cancel())
        e.bind("<FocusOut>", lambda _e: self._commit())

    def _cancel(self):
        if self._editor:
            self._editor[0].destroy()
            self._editor = None

    def _commit(self, next_col=False):
        if not self._editor:
            return "break"
        e, iid, col = self._editor
        text = e.get()
        self._editor = None
        e.destroy()
        if iid in self.data and text != self.set(iid, col):
            self._save(iid, col, text)
        if next_col:
            nxt = next((c for c in range(col + 1, len(self.columns))
                        if not self._is_locked(c, iid)), None)
            if nxt is not None:
                self.after(10, lambda: self._edit(iid, nxt))
        return "break"

    def _save(self, iid, col, value):
        if iid not in self.data:
            return
        self.set(iid, col, value)
        if getattr(self, "_base", None):
            self.measure()                          # новое значение может быть шире
        if callable(self.on_cell_saved):
            self.on_cell_saved(iid, col, value)

    # ------------------------------------------ ширина колонок мышью (как в Treeview)
    def _border_at(self, x):
        """Номер колонки, правая граница которой под курсором (±5 px), иначе None."""
        cx, acc = self.head.canvasx(x), 0
        for k, w in enumerate(self.widths):
            acc += w
            if abs(cx - acc) <= px(8):
                return k
        return None

    def _head_motion(self, event):
        if self._drag is None:
            on_border = self._border_at(event.x) is not None
            self.head.configure(cursor="sb_h_double_arrow" if on_border else "")
            if on_border:
                self._tip_hide()
            else:
                self._head_tip(event)

    def _resize_start(self, event):
        k = self._border_at(event.x)
        if k is not None:
            self._drag = (k, event.x, self.widths[k])
            self._manual = list(self.widths)

    def _resize_drag(self, event):
        if self._drag is None:
            return
        k, x0, w0 = self._drag
        self._manual[k] = max(px(30), w0 + event.x - x0)
        self._draw()

    def _resize_end(self, _event):
        if self._drag is not None and callable(getattr(self, "on_widths", None)):
            self.on_widths(self._manual)
        self._drag = None

    def _resize_reset(self, event):
        """Двойной щелчок по границе - снова авто-ширины по ширине таблицы."""
        if self._border_at(event.x) is not None:
            self._manual = None
            self._schedule()
            if callable(getattr(self, "on_widths", None)):
                self.on_widths(None)

    # ------------------------------------------------- подсказка заголовка
    def _head_tip(self, event):
        x, acc = self.head.canvasx(event.x), 0
        for k, w in enumerate(self.widths):
            acc += w
            if x < acc:
                full = self.columns[k]
                if self.short.get(full, full) != full:
                    if self._tip is None:
                        self._tip = tk.Label(self.winfo_toplevel(), bg="#FFFFE0", fg="black",
                                             bd=1, relief="solid", font=("Recoleta", -px(13)))
                    self._tip.configure(text=full)
                    top = self.winfo_toplevel()
                    self._tip.place(x=event.x_root - top.winfo_rootx() + 12,
                                    y=event.y_root - top.winfo_rooty() + 14)
                    self._tip.lift()
                    return
                break
        self._tip_hide()

    def _tip_hide(self):
        if self._tip is not None:
            self._tip.place_forget()
