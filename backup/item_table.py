# -*- coding: utf-8 -*-
"""
Нижняя таблица изделий - вкладки по этапам (как вкладки в fire_test_app):
    До отверждения | После отверждения | Сборка | Применение

В каждой вкладке: № | Статус | графы этого этапа. Ввод:
    * списки (статус, марка, ответственный, позиция, тип корпуса) - выпадающим списком;
    * даты - календарём (date_picker), текст в ячейку не набирается;
    * расчётные графы (% от расчётного, % недовеса, отверждение) - только чтение.
ПКМ по строке: статус, расширенные параметры (скрытые графы, напр. температура), карточка.
"""

import tkinter as tk
from tkinter import ttk, messagebox as mb

import customtkinter

import tp_calc
import lifecycle as lc
from date_picker import DatePicker
from db import GROUPS, GROUP_TITLES
from files_to_ui.editable_table import EditableTabel
from ui_scale import px
import ui_scale

# Вид нижней таблицы: "canvas" - таблица на холсте со скруглениями (canvas_table.py, тест),
# "tree" - прежний ttk.Treeview в скруглённой рамке (копия - backup/frame_table/)
TABLE_IMPL = "canvas"

DATE_TYPES = ("дата", "дата-время")
CALC_LOCKED = ("pct_nominal", "pct_short", "cure_hours")


def darker(hex_color, k=0.82):
    hex_color = hex_color.lstrip("#")
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02X%02X%02X" % (int(r * k), int(g * k), int(b * k))


class ItemGrid(EditableTabel):
    """EditableTabel + календарь для дат + выделение, не закрывающее цвет строки."""

    def __init__(self, master, date_cols=None, **kw):
        super().__init__(master, **kw)
        self.date_cols = date_cols or {}          # номер столбца -> с временем?
        self.bind("<<TreeviewSelect>>", lambda _e: self._mark_selection(), add="+")

    def get_click_info(self, event, type_event):
        if type_event and event is not None:
            if self.identify_region(event.x, event.y) == "cell":
                row = self.identify_row(event.y)
                col = self._col_index(self.identify_column(event.x))
                if row and col in self.date_cols and not self._is_locked(col, row):
                    self.clear_popups()
                    self._open_calendar(row, col)
                    return "break"
        return super().get_click_info(event, type_event)

    # ------------------------------------------------------- редакторы ячеек
    # Штатные редакторы EditableTabel - CTk-виджеты: CTk масштабирует их шрифт и
    # размеры, поэтому поле было крупнее ячейки, тёмным и съезжало. Здесь они
    # заменены обычными tk-виджетами: тот же шрифт, что в ячейке, белый фон,
    # размер и место - ровно по ячейке (в пикселях Treeview).
    def set_style(self, fonts_size):
        super().set_style(fonts_size)
        if getattr(self, "_native_popups", False):
            return
        self._native_popups = True
        # пустое поле под строками - цветом панели (в светлой теме было белым)
        mode = 1 if customtkinter.get_appearance_mode() == "Dark" else 0
        panel = customtkinter.ThemeManager.theme["CTkFrame"]["fg_color"][mode]
        ttk.Style().configure(self.name, fieldbackground=panel)
        self.cell_font = ("Recoleta", -fonts_size[0])
        self.EntryPopup.destroy()
        self.ComboboxPopup.destroy()
        self.EntryPopup = tk.Entry(self, font=self.cell_font, justify="center", bd=0,
                                   bg="white", fg="black", insertbackground="black",
                                   highlightthickness=2, highlightcolor="#4F81BD",
                                   highlightbackground="#4F81BD", exportselection=False)
        self.EntryPopup.bind("<Key>", self.move_and_save)
        self.EntryPopup.bind("<FocusOut>", self._on_popup_focus_out, add="+")
        self.EntryPopup.bind("<Escape>", lambda _e: self.cancel_popups(), add="+")
        style = ttk.Style()
        style.configure("Cell.TCombobox", fieldbackground="white", background="white",
                        foreground="black", arrowsize=px(14), padding=0)
        style.map("Cell.TCombobox", fieldbackground=[("readonly", "white")],
                  foreground=[("readonly", "black")],
                  selectbackground=[("readonly", "white")],
                  selectforeground=[("readonly", "black")])
        self.ComboboxPopup = ttk.Combobox(self, font=self.cell_font, state="readonly",
                                          justify="center", style="Cell.TCombobox")
        self.ComboboxPopup.option_add("*TCombobox*Listbox.font", self.cell_font)
        self.ComboboxPopup.bind("<<ComboboxSelected>>", self._combo_chosen)
        self.ComboboxPopup.bind("<Key>", self.move_and_save)
        self.ComboboxPopup.bind("<Escape>", lambda _e: self.cancel_popups(), add="+")

    def _cell_box(self, rowid, column):
        self.update_idletasks()
        return self.bbox(rowid, column)

    def popup_entry(self, rowid, column):
        box = self._cell_box(rowid, column)
        if not box:
            return "break"
        x, y, w, h = box
        self.ComboboxPopup.place_forget()
        self.EntryPopup.delete(0, tk.END)
        self.EntryPopup.insert(0, self.item(rowid, "values")[self._col_index(column)])
        self.EntryPopup.place(x=x, y=y, width=w, height=h)
        self.EntryPopup.lift()
        self.EntryPopup.select_range(0, tk.END)
        self.EntryPopup.icursor(tk.END)
        self.after(10, self.EntryPopup.focus_set)
        self.row_id, self.col_id = rowid, column

    def popup_combobox(self, rowid, column):
        """Список вариантов - свой: белый, шрифтом ячейки, шириной в ячейку,
        открывается прямо под ней; выбор сохраняется сразу."""
        box = self._cell_box(rowid, column)
        if not box:
            return "break"
        cell = [self.index(rowid), self._col_index(column)]
        if cell not in self.combobox_fields_list:
            return "break"
        k = self.combobox_fields_list.index(cell)
        values = [str(v) for v in self.combo_values_list[k]] if k < len(self.combo_values_list) else []
        self.cancel_popups()
        x, y, w, h = box
        CellList(self, values, self.set(rowid, column), self.cell_font,
                 self.winfo_rootx() + x, self.winfo_rooty() + y + h, w,
                 lambda value, r=rowid, c=cell[1]: self._list_chosen(r, c, value), cell_h=h)
        return "break"

    def _list_chosen(self, rowid, col, value):
        if not self.exists(rowid):
            return
        self.set(rowid, col, value)
        self._notify_cell_saved(rowid, col, value)

    def _combo_chosen(self, _event=None):
        """Выбор из списка сохраняется сразу."""
        try:
            self.save_current_data()
        except ValueError:
            return
        self.clear_popups()

    def _open_calendar(self, row, col):
        bbox = self.bbox(row, f"#{col + 1}")
        if not bbox:
            return
        x = self.winfo_rootx() + bbox[0]
        y = self.winfo_rooty() + bbox[1] + bbox[3]
        value = self.item(row, "values")[col]

        def done(text):
            if not self.exists(row):
                return
            self.set(row, col, text)
            self._notify_cell_saved(row, col, text)
        DatePicker(self.winfo_toplevel(), x, y, value, self.date_cols[col], done)

    def _mark_selection(self):
        sel = set(self.selection())
        for iid in self.get_children():
            tags = [t for t in self.item(iid, "tags") if not t.startswith("sel_")]
            if iid in sel and tags:
                tags.append("sel_" + tags[0][3:])
            self.item(iid, tags=tags)
        if getattr(self, "_corners", None):
            self.after_idle(self._place_corners)

    # ------------------------------------------------- скруглённые углы
    # Treeview всегда прямоугольный. На углы кладём крошечные холсты цвета фона
    # с четвертью круга цвета таблицы - острый угол закрыт, край выглядит скруглённым.
    # Верхние углы - по заголовку, нижние - по низу последней строки.
    def round_corners(self, radius):
        self._r = radius
        self._corners = [tk.Canvas(self.master, width=radius, height=radius, bd=0,
                                   highlightthickness=0) for _ in range(4)]
        for c in self._corners:
            c.bind("<Button-1>", lambda e: "break")
        self.bind("<Configure>", lambda _e: self.after_idle(self._place_corners), add="+")
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>", "<<TreeviewOpen>>"):
            self.bind(seq, lambda _e: self.after_idle(self._place_corners), add="+")
        self.after_idle(self._place_corners)

    def _outer_bg(self):
        w = self.master
        while w is not None:
            try:
                color = w.cget("fg_color")
                if color != "transparent":
                    color = w._apply_appearance_mode(color)
                    break
            except (tk.TclError, AttributeError, ValueError):
                try:
                    color = w.cget("bg")
                    break
                except tk.TclError:
                    pass
            w = w.master
        else:
            return "white"
        r, g, b = (v // 257 for v in self.winfo_rgb(color))
        return f"#{r:02x}{g:02x}{b:02x}"

    def _row_bg(self, iid):
        for tag in self.item(iid, "tags"):           # у Treeview побеждает первый тег
            bg = self.tag_configure(tag, "background")
            if bg:
                return bg
        return ttk.Style().lookup(getattr(self, "name", "Treeview"), "background") or "white"

    def _place_corners(self):
        if not self.winfo_exists() or not getattr(self, "_corners", None):
            return
        r, w, h = self._r, self.winfo_width(), self.winfo_height()
        if w < 4 * r or h < 2 * r:
            return
        outer = self._outer_bg()
        kids = self.get_children()
        bottom, bottom_color = h, outer
        if kids:
            box = self.bbox(kids[-1])
            if box:
                bottom = min(h, box[1] + box[3])
                bottom_color = self._row_bg(kids[-1])
        head = "lightsteelblue" if str(self.cget("show")).find("headings") >= 0 else bottom_color
        spec = [(0, 0, head, (0, 0, 2 * r, 2 * r)),
                (w - r, 0, head, (-r, 0, r, 2 * r)),
                (0, bottom - r, bottom_color, (0, -r, 2 * r, r)),
                (w - r, bottom - r, bottom_color, (-r, -r, r, r))]
        for c, (x, y, inner, oval) in zip(self._corners, spec):
            c.configure(bg=outer)
            c.delete("all")
            c.create_oval(*oval, fill=inner, outline=inner)
            c.place(in_=self, x=x, y=y)
            c.tk.call("raise", c._w, self._w)       # Canvas.lift - это tag_raise


class CellList(tk.Toplevel):
    """Выпадающий список для ячейки таблицы в стиле приложения."""

    MAX_ROWS = 10

    def __init__(self, table, values, current, font, x, y, width, on_pick, cell_h=0):
        super().__init__(table)
        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.on_pick = on_pick
        self.configure(bg="#4F81BD")                   # тонкая рамка
        body = tk.Frame(self, bg="white")
        body.pack(fill="both", expand=True, padx=1, pady=1)
        rows = min(len(values), self.MAX_ROWS) or 1
        self.lb = tk.Listbox(body, font=font, height=rows, bg="white", fg="black",
                             selectbackground="lightsteelblue", selectforeground="black",
                             activestyle="none", bd=0, highlightthickness=0,
                             exportselection=False, justify="center")
        for v in values:
            self.lb.insert(tk.END, v)
        if len(values) > self.MAX_ROWS:
            # полоса прокрутки - как во всём приложении (CTk), на белом фоне списка
            sb = customtkinter.CTkScrollbar(body, orientation="vertical", command=self.lb.yview,
                                            width=12, fg_color="white", corner_radius=6,
                                            button_color="gray70",
                                            button_hover_color="lightsteelblue")
            self.lb.configure(yscrollcommand=sb.set)
            sb.pack(side="right", fill="y")
        self.lb.pack(side="left", fill="both", expand=True)
        if current in values:
            i = values.index(current)
            self.lb.selection_set(i)
            self.lb.see(i)
        self.lb.bind("<Motion>", self._hover)
        self.lb.bind("<ButtonRelease-1>", self._pick)
        self.lb.bind("<Return>", self._pick)
        self.bind("<Escape>", lambda _e: self.destroy())
        self.update_idletasks()
        import tkinter.font as tkfont
        f = tkfont.Font(font=font)
        widest = max([f.measure(v) for v in values] or [0]) + px(28)
        if len(values) > self.MAX_ROWS:
            widest += px(12)
        width = max(width, widest)                     # длинные варианты не обрезаются
        h = self.winfo_reqheight()
        sh = self.winfo_screenheight()
        if y + h > sh - 40:                            # не влезает вниз - открываем вверх
            y = max(0, y - h - cell_h)
        self.geometry(f"{int(width)}x{h}+{int(x)}+{int(y)}")
        self.deiconify()
        self.after(30, self._grab)

    def _grab(self):
        try:
            self.lb.focus_force()
            self.grab_set()
        except tk.TclError:
            pass
        self.bind("<Button-1>", self._outside, add="+")

    def _outside(self, event):
        x, y = event.x_root, event.y_root
        if not (self.winfo_rootx() <= x < self.winfo_rootx() + self.winfo_width()
                and self.winfo_rooty() <= y < self.winfo_rooty() + self.winfo_height()):
            self.destroy()

    def _hover(self, event):
        i = self.lb.nearest(event.y)
        self.lb.selection_clear(0, tk.END)
        self.lb.selection_set(i)

    def _pick(self, _event=None):
        sel = self.lb.curselection()
        if not sel:
            return
        value = self.lb.get(sel[0])
        callback = self.on_pick
        self.destroy()
        callback(value)


class ItemTabs(customtkinter.CTkTabview):
    """Вкладки по этапам для изделий одного типа (обычно - выбранной партии)."""

    def __init__(self, master, app, type_row, items, select_id=None, include_hidden=False,
                 **kw):
        # вкладки сливаются с панелью: без отдельной подложки и тёмной полосы
        # под кнопками; кнопки - как переключатели графика (серые/lightsteelblue)
        super().__init__(master, corner_radius=10, height=220, fg_color="transparent",
                         border_width=0,
                         segmented_button_fg_color=("gray78", "gray30"),
                         segmented_button_selected_color="lightsteelblue",
                         segmented_button_selected_hover_color="lightsteelblue",
                         segmented_button_unselected_color=("gray95", "gray85"),
                         segmented_button_unselected_hover_color=("gray85", "gray75"),
                         text_color="black", command=self._remember_tab, **kw)
        self.app, self.db, self.type_row = app, app.db, type_row
        self.items = items
        self.fields = self.db.fields(type_row["id"])
        self.tables = {}
        self.row_items = {}
        statuses = self.db.statuses()
        self.status_names = [s["name"] for s in statuses]
        self.status_colors = {s["name"]: s["color"] for s in statuses}
        for grp in (GROUPS if include_hidden else GROUPS[:-1]):
            fields = [f for f in self.fields if (f["grp"] or "сборка") == grp]
            if not fields:
                continue
            tab = self.add(GROUP_TITLES[grp])
            build = self._build_canvas if TABLE_IMPL == "canvas" else self._build
            self.tables[grp] = build(tab, fields, select_id, grp)
        last = self.db.get_setting("table_tab")
        if last in [GROUP_TITLES[g] for g in self.tables]:
            self.set(last)

    def selected_item_id(self):
        """Изделие, выбранное в активной вкладке."""
        for grp, title in GROUP_TITLES.items():
            if title == self.get() and grp in self.tables:
                t = self.tables[grp]
                sel = t.selection()
                return self.row_items[t].get(sel[0]) if sel else None
        return None

    def _remember_tab(self):
        self.db.set_setting("table_tab", self.get())

    # ---------------------------------------------------------------- строим
    def _build(self, tab, fields, select_id, grp=""):
        db = self.db
        headings = ["№", "Статус"] + [f["name"] + (f", {f['unit']}" if f["unit"] else "")
                                      for f in fields]
        text_cols = [0, 1] + [i + 2 for i, f in enumerate(fields) if f["data_type"] != "число"]
        locked = [0] + [i + 2 for i, f in enumerate(fields) if f["calc"] in CALC_LOCKED]
        date_cols = {i + 2: f["data_type"] == "дата-время"
                     for i, f in enumerate(fields) if f["data_type"] in DATE_TYPES}
        choices = [db.choices(f) for f in fields]
        combo_cells, combo_values = [], []
        for r, it in enumerate(self.items):
            # статус: текущий, допустимые следующие этапы, остальные - с замком (пароль)
            combo_cells.append([r, 1]); combo_values.append(lc.choices(self.db, it["status"]))
            for i, ch in enumerate(choices):
                if ch:
                    combo_cells.append([r, i + 2]); combo_values.append(ch)
        # таблица внутри скруглённой рамки (сам Treeview скруглить нельзя)
        holder = customtkinter.CTkFrame(tab, corner_radius=10, border_width=2,
                                        border_color="lightsteelblue")
        holder.pack_propagate(False)              # широкая таблица не раздвигает окно
        holder.pack(fill="both", expand=True, padx=7, pady=7)
        table = ItemGrid(holder, date_cols=date_cols, combobox_fields_list=combo_cells,
                         combo_values_list=combo_values, cols_not_to_modify=locked,
                         text_columns=text_cols, columns=headings, show="headings")
        table.allow_empty_columns = list(range(2, len(headings)))
        table.set_style([px(15), px(14), px(30)])
        # выбранная строка сохраняет цвет статуса (по умолчанию ttk красит её серым)
        style = ttk.Style()
        style.map(table.name, background=[], foreground=[])
        widths = [px(170), px(150)] + [px(max(110, min(240, 9 * len(h)))) for h in headings[2:]]
        table.set_headings_size(headings, widths)
        for h in headings:
            table.column(h, stretch=False)
        # вертикальной полосы нет - строки листаются колесом; горизонтальная
        # появляется только когда колонки не помещаются по ширине
        xs = customtkinter.CTkScrollbar(holder, orientation="horizontal", command=table.xview)
        table.configure(xscrollcommand=xs.set)
        table._xs = xs
        table.pack(side="left", fill="both", expand=True, padx=px(7), pady=px(7))
        # колонки растягиваются на всю ширину панели (как таблицы в fire_test_app);
        # если места меньше суммы минимальных ширин - остаются минимальные + прокрутка
        table._base = widths
        table.bind("<Configure>", lambda e, t=table, h=headings:
                   self._fit_columns(t, h, t._base, e.width), add="+")
        bold = ("Recoleta", -px(15), "bold")
        for name, color in self.status_colors.items():
            table.tag_configure("st_" + name, background=color, foreground="black")
            table.tag_configure("sel_" + name, background=darker(color), font=bold)

        rows = {}
        for it in self.items:
            row = [it["number"], it["status"]] + self.app.display_values(it, fields)
            iid = table.insert("", tk.END, values=row, tags=("st_" + it["status"],))
            rows[iid] = it["id"]
            # в «Плане» данные не вносятся; моменты отверждения - после перевода в него
            if not lc.editable(it["status"]):
                table.lock_cells(iid, range(2, len(headings)))
            elif it["status"] == lc.WORK:
                table.lock_cells(iid, [i + 2 for i, f in enumerate(fields)
                                       if f["name"] in ("Начало отверждения", "Конец отверждения")])
            if it["id"] == select_id or it["id"] in getattr(self.app, "multi_sel", ()):
                table.selection_add(iid)
                table.see(iid)
        self.row_items[table] = rows
        table._grp = grp
        self._measure_columns(table, headings)
        table.on_cell_saved = lambda row_id, col, value, t=table, fs=fields: \
            self._saved(t, fs, row_id, col, value)
        table.bind("<Button-3>", lambda e, t=table: self._context(t, e), add="+")
        table._mark_selection()
        table.bind("<<TreeviewSelect>>", lambda _e, t=table: self._row_selected(t), add="+")
        return table

    def _build_canvas(self, tab, fields, select_id, grp=""):
        """Та же таблица на холсте (canvas_table.CanvasTable)."""
        from canvas_table import CanvasTable
        db = self.db
        headings = ["№", "Статус"] + [f["name"] + (f", {f['unit']}" if f["unit"] else "")
                                      for f in fields]
        locked = [0] + [i + 2 for i, f in enumerate(fields) if f["calc"] in CALC_LOCKED]
        date_cols = {i + 2: f["data_type"] == "дата-время"
                     for i, f in enumerate(fields) if f["data_type"] in DATE_TYPES}
        choices = [db.choices(f) for f in fields]
        combo_cells, combo_values = [], []
        for r, it in enumerate(self.items):
            combo_cells.append([r, 1]); combo_values.append(lc.choices(self.db, it["status"]))
            for i, ch in enumerate(choices):
                if ch:
                    combo_cells.append([r, i + 2]); combo_values.append(ch)
        table = CanvasTable(tab, headings, combobox_fields_list=combo_cells,
                            combo_values_list=combo_values, cols_not_to_modify=locked,
                            date_cols=date_cols)
        table.pack(fill="both", expand=True, padx=px(7), pady=px(7))
        for name, color in self.status_colors.items():
            table.tag_configure("st_" + name, background=color, foreground="black")
            table.tag_configure("sel_" + name, background=darker(color))
        rows = {}
        for it in self.items:
            row = [it["number"], it["status"]] + self.app.display_values(it, fields)
            iid = table.insert("", tk.END, values=row, tags=("st_" + it["status"],))
            rows[iid] = it["id"]
            if not lc.editable(it["status"]):
                table.lock_cells(iid, range(2, len(headings)))
            elif it["status"] == lc.WORK:
                table.lock_cells(iid, [i + 2 for i, f in enumerate(fields)
                                       if f["name"] in ("Начало отверждения", "Конец отверждения")])
        self.row_items[table] = rows
        table._grp = grp
        shown = {h: ("Исход" if h == "Статус" and grp == "применение" else self._wrap(h))
                 for h in headings}
        table.measure(shown)
        sel = [iid for iid, i in rows.items()
               if i == select_id or i in getattr(self.app, "multi_sel", ())]
        if sel:
            table.sel = sel                      # без события: таблица только создаётся
            table.after_idle(lambda: table.see(sel[0]))
        table.on_cell_saved = lambda row_id, col, value, t=table, fs=fields: \
            self._saved(t, fs, row_id, col, value)
        table.on_context = lambda e, t=table: self._context(t, e)
        # ширины колонок, заданные мышью, - запоминаются для типа и вкладки
        import json
        key = f"colw_{self.type_row['id']}_{grp}"
        try:
            saved = json.loads(self.db.get_setting(key, "") or "null")
        except ValueError:
            saved = None
        if saved and len(saved) == len(headings):
            table._manual = [px(w) for w in saved]
        table.on_widths = lambda ws, k=key: self.db.set_setting(
            k, json.dumps([round(w / ui_scale.K) for w in ws]) if ws else "")
        table.bind("<<TreeviewSelect>>", lambda _e, t=table: self._row_selected(t), add="+")
        return table

    def has_item(self, item_id):
        return any(item_id in rows.values() for rows in self.row_items.values())

    def select_item(self, item_id):
        """Выделить строку изделия во всех вкладках (без пересоздания таблицы)."""
        for table, rows in self.row_items.items():
            for iid, i in rows.items():
                if i == item_id:
                    table.selection_set(iid)
                    table.see(iid)
                    table._mark_selection()

    def _row_selected(self, table):
        """Выбор строки в таблице -> то же изделие на графике и на плитках."""
        sel = table.selection()
        item_id = self.row_items.get(table, {}).get(sel[0]) if sel else None
        if item_id and item_id != self.app.selected_item_id:
            self.app.highlight_item(item_id)

    # сокращения для длинных заголовков (полное название - подсказкой при наведении)
    ABBR = [("Масса корпуса, оснастки, топлива", "М. корп.+осн.+топл."),
            ("Масса оснастки в сборе", "М. оснастки"), ("Масса корпуса", "М. корпуса"),
            ("Масса с топливом", "М. с топливом"), ("Масса топлива", "М. топлива"),
            ("Первичный % недовеса", "Перв. % недовеса"),
            ("% итогового недовеса", "% недовеса"), ("% от расчётного", "% от расч."),
            ("Начало отверждения", "Начало отв."), ("Конец отверждения", "Конец отв."),
            ("Отверждение, часов", "Отв., ч"), ("Расширенные комментарии", "Комментарии"),
            ("Дата заливки", "Заливка"), ("Дата отгрузки", "Отгрузка"),
            ("Дата испытания", "Испытание"), ("Дата сборки", "Сборка"),
            ("Ответственный", "Ответств.")]

    @classmethod
    def _wrap(cls, text, limit=14):
        if len(text) <= limit:
            return text
        for full, short in cls.ABBR:
            if text.startswith(full):
                return short + text[len(full):]
        return text

    def _heading_tip(self, table, event):
        """Подсказка с полным названием графы над сокращённым заголовком."""
        tip = getattr(table, "_tip", None)
        if table.identify_region(event.x, event.y) != "heading":
            if tip is not None:
                tip.place_forget()
            return
        col = table.identify_column(event.x)
        try:
            full = table["columns"][int(col[1:]) - 1]
        except (ValueError, IndexError):
            return
        if table.heading(full, "text") == full:
            if tip is not None:
                tip.place_forget()
            return
        if tip is None:
            tip = table._tip = tk.Label(table.master, bg="#FFFFE0", fg="black", bd=1,
                                        relief="solid", font=("Recoleta", -px(13)))
        tip.configure(text=full)
        tip.place(x=table.winfo_x() + event.x + 12, y=table.winfo_y() + event.y + 14)
        tip.lift()

    def _measure_columns(self, table, headings):
        """Ширина колонки = по реальному тексту заголовка (в 2 строки) и значений."""
        import tkinter.font as tkfont
        cell = tkfont.Font(family="Recoleta", size=-px(15))
        head = tkfont.Font(family="Recoleta", size=-px(14), weight="bold")
        rows = table.get_children()
        base, mins = [], []
        for h in headings:
            # во вкладке «Применение» статус - это исход (стенд/ЛИ/детонация...)
            shown = "Исход" if h == "Статус" and getattr(table, "_grp", "") == "применение" \
                else self._wrap(h)
            table.heading(h, text=shown)
            hw = head.measure(shown) + px(16)                 # заголовок не обрезаем
            cw = max([cell.measure(str(table.set(r, h))) for r in rows] or [0])
            cw = min(cw * 1.1, px(230)) + px(16)              # длинный текст - не шире 230
            base.append(max(hw, cw, px(56)))
            mins.append(hw)
        mins[0], mins[1] = base[0], base[1]          # номер и статус не сжимаются
        table._mins = mins
        table.bind("<Motion>", lambda e, t=table: self._heading_tip(t, e), add="+")
        table.bind("<Leave>", lambda e, t=table: getattr(t, "_tip", None) and t._tip.place_forget(),
                   add="+")
        table._base = base
        table._fit_w = 0
        self._fit_columns(table, headings, base, table.winfo_width())

    @staticmethod
    def _fit_columns(table, headings, base, width):
        """Колонки растягиваются на всю ширину. Если места мало - сжимаются
        значения, но не заголовки; прокрутка - только если не влезают и заголовки."""
        if width <= 1 or abs(getattr(table, "_fit_w", 0) - width) < 4:
            return
        table._fit_w = width
        mins = getattr(table, "_mins", base)
        total, floor = sum(base), sum(mins)
        avail = width - 2
        if avail >= total:
            widths = [w * avail / total for w in base]
        elif avail > floor:
            k = (avail - floor) / max(1, total - floor)       # делим остаток пропорционально
            widths = [m + (w - m) * k for w, m in zip(base, mins)]
        else:
            widths = mins
        for h, w, m in zip(headings, widths, mins):
            table.column(h, width=int(w), minwidth=int(m))
        need_scroll = floor > avail
        xs = getattr(table, "_xs", None)
        if xs is not None:
            if need_scroll and not xs.winfo_ismapped():
                xs.pack(side="bottom", fill="x", before=table, padx=px(9), pady=(0, px(6)))
            elif not need_scroll and xs.winfo_ismapped():
                xs.pack_forget()

    # -------------------------------------------------------------- правка
    def _saved(self, table, fields, row_id, col, value):
        """Сохранение ячейки. Если в таблице выделено несколько строк (Ctrl/Shift,
        или плитки выделены в потоке) и правится одна из них - значение получают все."""
        sel = list(table.selection())
        rows = sel if row_id in sel and len(sel) > 1 else [row_id]
        ids = [self.row_items[table][r] for r in rows]
        self.apply_value(ids, col, value, fields, table, row_id)

    def apply_value(self, ids, col, value, fields, table=None, row_id=None):
        """Записать значение графы col (1 - статус) всем изделиям ids."""
        import dialogs
        asked = {}

        def pw(reason):                      # пароль спрашиваем один раз на всю группу
            if "ok" not in asked:
                n = f"{len(ids)} шт.: " if len(ids) > 1 else ""
                asked["ok"] = dialogs.ask_password(self.app, n + reason)
            return asked["ok"]
        if col == 1:
            # смена этапа - через жизненный цикл (фиксация моментов, пароль на «назад»)
            changed = [i for i in ids if lc.change_status(self.db, i, value, ask_password=pw)]
            if changed:
                self.app.after_idle(lambda: (self.app._draw_table(),
                                             [self.app.soft_update(i) for i in changed]))
            elif table is not None and row_id is not None:
                table.set(row_id, 1, self.db.item(ids[0])["status"])
            return
        f = fields[col - 2]
        if f["data_type"] in DATE_TYPES and value and tp_calc.parse_dt(value) is None:
            mb.showerror("Дата", f"Не распознано: {value}")
            return
        done = []
        for item_id in ids:
            if f["name"] in ("Начало отверждения", "Конец отверждения") and value:
                when = tp_calc.parse_dt(value)
                ok = (lc.set_cure_start if f["name"].startswith("Начало") else lc.set_cure_end)(
                    self.db, item_id, when, ask_password=pw)
                if not ok:
                    continue
            else:
                self.db.set_value(item_id, f["name"], value)
            done.append(item_id)
        # без полной перерисовки: только эти строки во всех вкладках, плитки и график
        for item_id in ids:
            self.update_item(item_id)
        self.app.after_idle(lambda: [self.app.soft_update(i) for i in done])
        if getattr(self, "on_change", None):
            self.on_change()

    def select_items(self, item_ids):
        """Выделить несколько строк (плитки, выделенные Ctrl/Shift в потоке)."""
        for table, rows in self.row_items.items():
            iids = [iid for iid, i in rows.items() if i in item_ids]
            table.selection_set(iids)
            table._mark_selection()

    def update_item(self, item_id):
        """Перезаписать строку изделия во всех вкладках (значения, расчёт, цвет статуса)."""
        it = self.db.item(item_id)
        for grp, table in self.tables.items():
            fields = [f for f in self.fields if (f["grp"] or "сборка") == grp]
            for iid, iid_item in self.row_items[table].items():
                if iid_item == item_id and table.exists(iid):
                    row = [it["number"], it["status"]] + self.app.display_values(it, fields)
                    table.item(iid, values=row, tags=("st_" + it["status"],))
            table._mark_selection()

    def _context(self, table, event):
        row = table.identify_row(event.y)
        if not row:
            return
        if row not in table.selection():
            table.selection_set(row)
        item_id = self.row_items[table][row]
        extra = []
        col = table._col_index(table.identify_column(event.x))
        fields = [f for f in self.fields if (f["grp"] or "сборка") == table._grp]
        if col is not None and col >= 1 and not table._is_locked(col, row):
            name = "Статус" if col == 1 else fields[col - 2]["name"]
            value = table.set(row, col) if col == 1 else self.db.values(item_id).get(name, "")
            short = value if len(str(value)) < 22 else str(value)[:21] + "…"
            sel = [self.row_items[table][r] for r in table.selection()]
            everyone = list(self.row_items[table].values())
            extra.append(("-", None))
            if len(sel) > 1:
                extra.append((f"«{name}» = {short or '(пусто)'} → выделенным ({len(sel)})",
                              lambda: self.apply_value(sel, col, value, fields)))
            extra.append((f"«{name}» = {short or '(пусто)'} → всей партии ({len(everyone)})",
                          lambda: self.apply_value(everyone, col, value, fields)))
        item_menu(self.app, event, item_id, extra=extra)


# ------------------------------------------------------- меню изделия (ПКМ)
def rename(app, kind, obj_id, current):
    """Новый номер изделия или партии - только по паролю."""
    import dialogs
    from tkinter import simpledialog
    what = "изделия" if kind == "item" else "партии"
    if not dialogs.ask_password(app, f"переименование {what} {current}"):
        return
    new = simpledialog.askstring("Переименование", f"Новый номер {what}:",
                                 initialvalue=current, parent=app)
    if not new:
        return
    try:
        done = (app.db.rename_item if kind == "item" else app.db.rename_batch)(obj_id, new)
    except ValueError as err:
        mb.showerror("Переименование", str(err), parent=app)
        return
    if done:
        sel = app.selected_item_id
        app.refresh(select=sel)


def item_menu(app, event, item_id, extra=None):
    """Общее меню ПКМ для строки таблицы и плитки."""
    import dialogs
    menu = tk.Menu(app, tearoff=0)
    it = app.db.item(item_id)
    # следующие этапы - сразу в меню; все статусы (назад - с замком) - в подменю
    for nxt in lc.forward(it["status"])[:3]:
        menu.add_command(label=f"→ {nxt}", command=lambda n=nxt: app.set_item_status(item_id, n))
    status = tk.Menu(menu, tearoff=0)
    for name in lc.choices(app.db, it["status"])[1:]:
        status.add_command(label=name, command=lambda n=name: app.set_item_status(item_id, n))
    menu.add_cascade(label="Статус", menu=status)
    menu.add_separator()
    if any(not why for _t, why in app.db.split_options(item_id)):
        menu.add_command(label="⑂ Разделить…", command=lambda: (
            setattr(app, "selected_item_id", item_id), app.cmd_split()))
    menu.add_command(label="Расширенные параметры…",
                     command=lambda: ExtraParams(app, item_id))
    menu.add_command(label="Карточка изделия (?)",
                     command=lambda: dialogs.InfoWindow(app, item_id))
    batch = app.db.batch(it["batch_id"])
    menu.add_separator()
    menu.add_command(label=f"Переименовать изделие {it['number']}… 🔒",
                     command=lambda: rename(app, "item", item_id, it["number"]))
    menu.add_command(label=f"Переименовать партию {batch['number']}… 🔒",
                     command=lambda: rename(app, "batch", batch["id"], batch["number"]))
    for label, cmd in (extra or []):
        if label == "-":
            menu.add_separator()
        else:
            menu.add_command(label=label, command=cmd)
    try:
        menu.tk_popup(event.x_root, event.y_root)
    finally:
        menu.grab_release()


class ExtraParams:
    """Скрытые графы изделия (вкладка «доп»: температура и т.п.)."""

    def __init__(self, app, item_id):
        db = app.db
        it = db.item(item_id)
        fields = [f for f in db.fields(it["type_id"]) if f["grp"] == "доп"]
        win = customtkinter.CTkToplevel(app)
        win.title(f"Расширенные параметры - {it['number']}")
        win.geometry("420x%d" % (120 + 46 * max(1, len(fields))))
        win.transient(app)
        win.after(60, win.grab_set)
        frame = customtkinter.CTkFrame(win)
        frame.pack(fill="both", expand=True, padx=10, pady=10)
        frame.columnconfigure(1, weight=1)
        if not fields:
            customtkinter.CTkLabel(frame, text="Скрытых граф у этого типа нет").pack(pady=20)
            return
        vals = db.values(item_id)
        entries = {}
        for r, f in enumerate(fields):
            customtkinter.CTkLabel(frame, text=f["name"] + (f", {f['unit']}" if f["unit"] else ""),
                                   anchor="w").grid(row=r, column=0, sticky="w", padx=8, pady=6)
            e = customtkinter.CTkEntry(frame)
            e.insert(0, vals.get(f["name"], "") or "")
            e.grid(row=r, column=1, sticky="ew", padx=8)
            entries[f["name"]] = e
        apply_batch = customtkinter.BooleanVar(value=False)
        customtkinter.CTkCheckBox(frame, text="Применить ко всей партии", variable=apply_batch).grid(
            row=len(fields), column=0, columnspan=2, sticky="w", padx=8, pady=(10, 0))

        def save():
            targets = db.items(batch_id=it["batch_id"]) if apply_batch.get() else [it]
            for t in targets:
                for name, e in entries.items():
                    db.set_value(t["id"], name, e.get().strip(), commit=False)
            db.con.commit()
            win.destroy()
            app.refresh(select=item_id)
        customtkinter.CTkButton(win, text="Сохранить", command=save).pack(pady=(0, 10))
