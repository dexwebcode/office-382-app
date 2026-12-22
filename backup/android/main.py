# =====================================================================
#  «Учёт изделий» — мобильная версия на Flet
#
#  Работает с той же базой, что и настольная программа:
#      ..\app_data\registry.sqlite
#  и с теми же правилами (модули db.py, lifecycle.py, tp_calc.py
#  подключаются из папки Item_reg через core.py).
#
#  Запуск на ПК:      flet run main.py
#  На телефоне:       приложение «Flet» + flet run --android main.py
#
#  Устройство экрана:
#      шапка  (← назад, заголовок, ⟳ обновить)
#      тело   (текущий экран)
#      низ    (вкладки: Изделия / Статистика / Партия)
#  Переходы вглубь (карточка изделия, выбор статуса, пароль...) кладутся
#  в стек; «←» снимает верхний экран.
# =====================================================================

import traceback
from datetime import datetime, timedelta

import flet as ft

import core
from core import LOCK, lc, tp_calc

# ------------------------------------------------------------- оформление
BG, CARD, TEXT, MUTED = "#F3F4F6", "#FFFFFF", "#111827", "#6B7280"
ACCENT, DANGER, LINE = "#1E88E5", "#C62828", "#E5E7EB"

# Насыщенные цвета точек на графиках (в базе — бледные цвета плиток).
DOT = {"План": "#90A4AE", "В работе": "#F9A825", "Отверждение": "#1E88E5",
       "В наличии": "#455A64", "Идёт на Лунь": "#0288D1", "Тест": "#EF6C00",
       "Брак": "#757575", "Разделено": "#7E57C2", "Авария": "#D32F2F",
       "Утилизирован": "#8D6E63", "Отгружено": "#00838F",
       "Стенд — успешно": "#43A047", "ЛИ — успешно": "#2E7D32",
       "Успешно отработал": "#2E7D32"}


def txt(s, size=14, bold=False, color=TEXT, **kw):
    return ft.Text(str(s), size=size, color=color,
                   weight=ft.FontWeight.BOLD if bold else None, **kw)


def button(label, on_click, kind="normal", expand=False):
    """Своя кнопка из Container — выглядит одинаково в любой версии Flet.
    kind: normal / primary / danger / ghost."""
    bg, fg = {"primary": (ACCENT, "#FFFFFF"), "danger": ("#FDECEA", DANGER),
              "ghost": ("transparent", ACCENT)}.get(kind, ("#E5E7EB", TEXT))
    return ft.Container(txt(label, 14, kind == "primary", fg), bgcolor=bg,
                        border_radius=10, padding=ft.Padding.symmetric(horizontal=14, vertical=10),
                        on_click=on_click, ink=True, expand=expand)


def chip(label, selected, on_click):
    return ft.Container(
        txt(label, 12, color="#FFFFFF" if selected else TEXT),
        bgcolor=ACCENT if selected else "#E5E7EB", border_radius=16,
        padding=ft.Padding.symmetric(horizontal=12, vertical=6), on_click=on_click, ink=True)


def card(*controls, padding=12, **kw):
    return ft.Container(ft.Column(list(controls), spacing=8), bgcolor=CARD,
                        border_radius=12, padding=padding, **kw)


def section(title):
    return txt(title, 13, True, MUTED)


# =====================================================================
class App:
    def __init__(self, page: ft.Page):
        self.page = page
        self.db = core.open_db()
        types = self.db.types()
        self.type_id = types[0]["id"] if types else None
        self.search = ""
        self.tab = "list"
        self.stack = []                 # [(заголовок, функция-построитель экрана)]
        self.stats_param = None
        self.stats_days = 90

        page.title = "Учёт изделий"
        page.bgcolor = BG
        page.padding = 0
        page.theme_mode = ft.ThemeMode.LIGHT
        try:                            # на ПК — окно размером с телефон
            page.window.width, page.window.height = 400, 800
        except AttributeError:
            pass

        self.title = txt("", 18, True)
        self.back_btn = ft.Container(txt("←", 22, color=ACCENT), padding=8,
                                     on_click=lambda e: self.safe(self.back), visible=False)
        header = ft.Container(
            ft.Row([self.back_btn, ft.Container(self.title, expand=True),
                    ft.Container(txt("⟳", 20, color=ACCENT), padding=8,
                                 on_click=lambda e: self.safe(self.render))]),
            bgcolor=CARD, padding=ft.Padding.symmetric(horizontal=8, vertical=4))
        self.body = ft.Container(expand=True, padding=12)
        self.bottom = ft.Row(spacing=0)
        page.add(ft.Column([header, self.body,
                            ft.Container(self.bottom, bgcolor=CARD)],
                           expand=True, spacing=0))
        self.render()

    # ------------------------------------------------------- служебное
    def safe(self, fn, *args):
        """Все обработчики идут через safe: блокировка базы + показ ошибки
        вместо падения приложения."""
        with LOCK:
            try:
                fn(*args)
            except Exception as ex:                    # noqa: BLE001
                traceback.print_exc()
                self.toast(f"Ошибка: {ex}")

    def on(self, fn, *args):
        """Готовый обработчик для on_click: self.on(self.open_item, 5)."""
        return lambda e: self.safe(fn, *args)

    def toast(self, msg):
        sb = ft.SnackBar(ft.Text(msg))
        if hasattr(self.page, "show_dialog"):
            self.page.show_dialog(sb)
        else:                                          # старые версии Flet
            self.page.open(sb)

    # -------------------------------------------------------- навигация
    def set_tab(self, tab):
        self.tab, self.stack = tab, []
        self.render()

    def push(self, title, builder):
        self.stack.append((title, builder))
        self.render()

    def back(self):
        if self.stack:
            self.stack.pop()
        self.render()

    def render(self):
        roots = {"list": ("Изделия", self.screen_list),
                 "stats": ("Статистика", self.screen_stats),
                 "new": ("Новая партия", self.screen_new_batch)}
        title, builder = self.stack[-1] if self.stack else roots[self.tab]
        self.title.value = title
        self.back_btn.visible = bool(self.stack)
        self.body.content = builder()
        self.bottom.controls = [
            ft.Container(txt(label, 13, self.tab == key, ACCENT if self.tab == key else MUTED,
                             text_align=ft.TextAlign.CENTER),
                         expand=True, padding=14, on_click=self.on(self.set_tab, key))
            for key, label in (("list", "📋 Изделия"), ("stats", "📊 Статистика"),
                               ("new", "＋ Партия"))]
        self.page.update()

    # -------------------------------------------- общие экраны-помощники
    def type_chips(self, on_pick, current, with_all=False):
        items = ([(None, "Все")] if with_all else []) + \
                [(t["id"], t["name"]) for t in self.db.types()]
        return ft.Row([chip(name, tid == current, self.on(on_pick, tid))
                       for tid, name in items], scroll=ft.ScrollMode.AUTO, spacing=6)

    def choose(self, title, options, current, on_pick):
        """Экран выбора из списка (вместо выпадающих списков — удобнее пальцем)."""
        def pick(value):
            self.stack.pop()
            on_pick(value)
            self.render()

        def build():
            rows = [ft.Container(
                txt(("✓ " if o == current else "   ") + (o or "— пусто —"), 15),
                bgcolor=CARD, border_radius=10, padding=14, on_click=self.on(pick, o), ink=True)
                for o in options]
            return ft.ListView(rows, spacing=6, expand=True)
        self.push(title, build)

    def ask_password(self, reason, on_ok):
        """Экран пароля. on_ok вызывается после верного ввода."""
        field = ft.TextField(label="Пароль", password=True, can_reveal_password=True,
                             autofocus=True, bgcolor=CARD)

        def check(_e=None):
            if self.db.check_password(field.value or ""):
                self.stack.pop()
                on_ok()
                self.render()
            else:
                field.error = "Неверный пароль" if hasattr(field, "error") else None
                field.error_text = "Неверный пароль"
                self.page.update()
        field.on_submit = lambda e: self.safe(check)
        self.push("Пароль 🔒", lambda: ft.Column(
            [txt(reason, 14, color=MUTED), field, button("Подтвердить", self.on(check), "primary")],
            spacing=12))

    # ==================================================== ЭКРАН: СПИСОК
    def screen_list(self):
        db = self.db
        search = ft.TextField(value=self.search, hint_text="Поиск по номеру", dense=True,
                              bgcolor=CARD, border_radius=10, expand=True)
        listing = ft.ListView(spacing=10, expand=True)

        def fill():
            q = (self.search or "").strip().lower()
            controls = []
            batches = sorted(db.batches(self.type_id), key=lambda b: b["id"], reverse=True)
            for b in batches:
                items = [it for it in db.items(batch_id=b["id"])
                         if not q or q in it["number"].lower()]
                if not items:
                    continue
                head = f"{b['number']}"
                sub = " · ".join(x for x in (b["tp_start"], b["recipe"]) if x)
                controls.append(ft.Column([
                    ft.Container(ft.Row([txt(head, 14, True), txt(sub, 12, color=MUTED),
                                         txt("▦ таблица", 12, color=ACCENT)], wrap=True),
                                 on_click=self.on(self.open_table, b["id"])),
                    ft.Row([self.tile(it, b) for it in items], wrap=True,
                           spacing=8, run_spacing=8)], spacing=6))
            if not controls:
                controls = [txt("Ничего не найдено", color=MUTED)]
            listing.controls = controls

        def on_search(e):
            self.search = e.control.value
            fill()
            self.page.update()
        search.on_submit = lambda e: self.safe(on_search, e)
        search.on_change = lambda e: self.safe(on_search, e)
        fill()
        return ft.Column([self.type_chips(self.pick_list_type, self.type_id),
                          ft.Row([search]), listing], spacing=10, expand=True)

    def pick_list_type(self, tid):
        self.type_id = tid
        self.render()

    def tile(self, it, batch):
        """Плитка изделия: короткий номер, этап, графы «на плитке»."""
        db = self.db
        short = it["number"][len(batch["number"]) + 1:] \
            if it["number"].startswith(batch["number"] + ".") else it["number"]
        lines = [txt(short, 18, True), txt(core.substatus(db, it), 11, color="#374151")]
        on_tile = [f for f in db.fields(it["type_id"]) if f["on_tile"]]
        if on_tile:
            vals = core.display_values(db, it, on_tile)
            for f in on_tile:
                if vals.get(f["name"]):
                    lines.append(txt(f"{f['name']}: {vals[f['name']]}", 10, color=MUTED,
                                     max_lines=1, overflow=ft.TextOverflow.ELLIPSIS))
        return ft.Container(ft.Column(lines, spacing=2), width=168,
                            bgcolor=db.status_color(it["status"]), border_radius=10,
                            border=ft.Border.all(1, LINE), padding=10,
                            on_click=self.on(self.open_item, it["id"]), ink=True)

    # =========================================== ЭКРАН: КАРТОЧКА ИЗДЕЛИЯ
    def open_item(self, item_id):
        it = self.db.item(item_id)
        self.push(it["number"], lambda: self.screen_item(item_id))

    def screen_item(self, item_id):
        db = self.db
        it = db.item(item_id)
        if it is None or it["deleted"]:
            return txt("Изделие удалено", color=MUTED)
        t = db.type_row(it["type_id"])
        batch = db.batch(it["batch_id"])
        parts = []

        # --- шапка: тип, партия, статус --------------------------------
        status_box = ft.Container(
            ft.Row([txt(it["status"], 15, True), txt("  изменить ›", 13, color=ACCENT)]),
            bgcolor=db.status_color(it["status"]), border_radius=10, padding=12,
            border=ft.Border.all(1, LINE), on_click=self.on(self.change_status_screen, item_id))
        parts.append(card(txt(f"{t['name']} · партия {batch['number']}", 13, color=MUTED),
                          status_box, txt(core.substatus(db, it), 12, color=MUTED)))

        # --- родство (деление) -----------------------------------------
        chain, tree = db.lineage(item_id)
        if chain or tree:
            rows = [self.link(a, 0, "↑ ") for a in chain]

            def walk(nodes, depth):
                for child, sub in nodes:
                    rows.append(self.link(child, depth, "↳ "))
                    walk(sub, depth + 1)
            walk(tree, 1)
            parts.append(card(section("Деление"), *rows))

        # --- графы по этапам -------------------------------------------
        fields = db.fields(it["type_id"])
        vals = core.display_values(db, it, fields)
        can_edit = lc.editable(it["status"])
        for grp in core.GROUPS:
            group_fields = [f for f in fields if (f["grp"] or "доп") == grp]
            if not group_fields:
                continue
            rows = [self.field_row(it, f, vals.get(f["name"], ""), can_edit) for f in group_fields]
            parts.append(card(section(core.GROUP_TITLES.get(grp, grp)), *rows))
        if not can_edit:
            parts.append(txt("В «Плане» данные не вносятся — сначала переведите изделие "
                             "«В работу».", 12, color=MUTED))

        # --- действия --------------------------------------------------
        options = db.split_options(item_id)
        actions = [button("▦ Таблица партии", self.on(self.open_table, it["batch_id"])),
                   button("🕘 История", self.on(self.open_history, it["number"]))]
        if options:
            allowed = [o for o, why in options if not why]
            if allowed:
                actions.append(button("⑂ Разделить", self.on(self.open_split, item_id)))
            else:
                parts.append(txt("⑂ Деление недоступно: " + options[0][1], 12, color=MUTED))
        actions.append(button("✕ Удалить", self.on(self.delete_item, item_id), "danger"))
        parts.append(ft.Row(actions, wrap=True, spacing=8))
        return ft.ListView(parts, spacing=10, expand=True)

    def link(self, it, depth, mark):
        return ft.Container(
            txt(f"{mark}{it['number']}  ·  {it['status']}", 13, color=ACCENT),
            padding=ft.Padding.only(left=12 * depth, top=4, bottom=4),
            on_click=self.on(self.open_item, it["id"]))

    # ------------------------------------------- графы: общая логика
    # Используется и карточкой изделия, и таблицей партии.
    CURE_CALC = ("cure_start", "cure_end")

    def cell_mode(self, it, f):
        """Как показывать графу: 'ro' — только чтение, 'list' — выбор из списка,
        'cure' — начало/конец отверждения (правка по правилам lifecycle),
        'edit' — обычный ввод."""
        if f["calc"] in core.CALC_LOCKED or not lc.editable(it["status"]):
            return "ro"
        if f["calc"] in self.CURE_CALC:
            # отверждение правится только когда оно уже началось
            return "cure" if it["status"] not in (lc.PLAN, lc.WORK) else "ro"
        if self.db.choices(f) is not None:
            return "list"
        return "edit"

    def save_value(self, item_id, f, raw, control=None):
        """Проверить и сохранить значение графы. control — поле ввода,
        под которым показать ошибку. Возвращает True, если сохранено сразу."""
        db = self.db
        it = db.item(item_id)
        v = (raw or "").strip()
        dtype = f["data_type"]
        hint = {"дата": "дд.мм.гггг", "дата-время": "дд.мм.гггг чч:мм"}.get(dtype, "")

        def err(msg):
            if control is not None:
                control.error_text = msg
                self.page.update()
            else:
                self.toast(msg)
            return False

        if dtype == "число" and v and core.to_float(v) is None:
            return err("Нужно число")
        if dtype.startswith("дата") and v and tp_calc.parse_dt(v) is None:
            return err("Формат: " + hint)
        if control is not None:
            control.error_text = None

        if f["calc"] in self.CURE_CALC:
            return self.save_cure(it, f["calc"], v, err)

        db.set_value(item_id, f["name"], v.replace(",", ".") if dtype == "число" else v)
        self.toast(f"{it['number']} · {f['name']}: сохранено")
        return True

    def save_cure(self, it, which, v, err):
        """Начало/конец отверждения — как в настольной версии:
        начало правится только по паролю; конец — свободно, но если отверждение
        выходит меньше минимума марки, нужен пароль."""
        moment = tp_calc.parse_dt(v)
        if moment is None:
            return err("Нужны дата и время")
        db, iid = self.db, it["id"]
        yes = (lambda _reason: True)          # пароль уже проверен экраном
        if which == "cure_start":
            self.ask_password(f"{it['number']}: правка начала отверждения",
                              lambda: (lc.set_cure_start(db, iid, moment, ask_password=yes),
                                       self.toast("Начало отверждения изменено")))
            return False
        start = tp_calc.parse_dt(it["cure_start"]) or \
            tp_calc.parse_dt(db.values(iid).get("Начало отверждения"))
        if start is None:
            return err("Нет начала отверждения")
        if moment <= start:
            return err("Конец раньше начала")
        h, mn = lc.hours(start, moment), lc.min_cure(db, iid)
        if h < mn:
            self.ask_password(f"{it['number']}: отверждение {h:g} ч меньше минимума марки {mn:g} ч",
                              lambda: (lc.set_cure_end(db, iid, moment, ask_password=yes),
                                       self.toast("Конец отверждения изменён")))
            return False
        lc.set_cure_end(db, iid, moment)
        self.toast(f"{it['number']}: отверждение {h:g} ч")
        return True

    def input_for(self, it, f, value, label=None, width=None, compact=False):
        """Поле ввода (или кнопка выбора) для графы. label=None — без подписи (таблица)."""
        db = self.db
        mode = self.cell_mode(it, f)
        if mode == "ro":
            return txt(value or "—", 13 if compact else 14, width=width,
                       max_lines=2, overflow=ft.TextOverflow.ELLIPSIS)
        if mode == "list":
            def picked(v, iid=it["id"], ff=f):
                self.save_value(iid, ff, v)
            return ft.Container(
                txt((value or ("—" if compact else "выбрать")) + " ›", 13, color=ACCENT,
                    max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                width=width, padding=ft.Padding.symmetric(vertical=8),
                on_click=self.on(self.choose, f["name"], [""] + db.choices(f), value, picked))
        kb = ft.KeyboardType.NUMBER if f["data_type"] == "число" else ft.KeyboardType.TEXT
        hint = {"дата": "дд.мм.гггг", "дата-время": "дд.мм.гггг чч:мм"}.get(f["data_type"])
        if mode == "cure":
            hint, kb = "дд.мм.гггг чч:мм", ft.KeyboardType.DATETIME
            label = label and (label + (" 🔒" if f["calc"] == "cure_start" else ""))
        multiline = not compact and f["name"] in ("Примечание", "Расширенные комментарии")
        tf = ft.TextField(label=label, value=value, keyboard_type=kb, hint_text=hint,
                          dense=True, width=width, text_size=13 if compact else None,
                          multiline=multiline, min_lines=1, max_lines=6 if multiline else 1,
                          border_radius=6,
                          content_padding=ft.Padding.symmetric(horizontal=6, vertical=8)
                          if compact else None)
        state = {"old": value or ""}

        def save(e, iid=it["id"], ff=f):
            v = (e.control.value or "").strip()
            if v == state["old"]:
                return
            if self.save_value(iid, ff, v, e.control):
                state["old"] = v
        tf.on_blur = lambda e: self.safe(save, e)
        tf.on_submit = lambda e: self.safe(save, e)
        return tf

    def field_row(self, it, f, value, can_edit):
        """Строка графы в карточке изделия."""
        label = f["name"] + (f", {f['unit']}" if f["unit"] else "")
        mode = self.cell_mode(it, f)
        if mode == "ro":
            return ft.Row([txt(label, 13, color=MUTED, expand=True), txt(value or "—", 14)])
        if mode == "list":
            return ft.Row([txt(label, 13, color=MUTED, expand=True),
                           self.input_for(it, f, value)])
        return self.input_for(it, f, value, label=label)

    # ================================================ ЭКРАН: ТАБЛИЦА ПАРТИИ
    def open_table(self, batch_id, grp=None):
        b = self.db.batch(batch_id)
        st = {"grp": grp}
        self.push(f"▦ {b['number']}", lambda: self.screen_table(batch_id, st))

    def screen_table(self, batch_id, st):
        """Строки — изделия партии, столбцы — графы выбранного этапа.
        Таблица прокручивается вбок; номер — первым столбцом в каждой строке."""
        db = self.db
        b = db.batch(batch_id)
        items = db.items(batch_id=batch_id)
        if not items:
            return txt("В партии нет изделий", color=MUTED)
        fields = db.fields(b["type_id"])
        groups = [g for g in core.GROUPS if any((f["grp"] or "доп") == g for f in fields)]
        if st["grp"] not in groups:
            st["grp"] = groups[0]

        def set_grp(g):
            st["grp"] = g
            self.render()
        cols = [f for f in fields if (f["grp"] or "доп") == st["grp"]]
        W_NUM, W_ST = 92, 112

        def col_w(f):
            if f["data_type"] == "дата-время" or f["calc"] in self.CURE_CALC:
                return 150
            if f["data_type"] == "дата":
                return 112
            if f["data_type"] == "число":
                return 90
            return 130

        def head(text, w, full=None):
            return ft.Container(txt(text, 11, True, MUTED, max_lines=2,
                                    overflow=ft.TextOverflow.ELLIPSIS),
                                width=w, tooltip=full or text)

        header = ft.Row([head("№", W_NUM), head("Статус", W_ST)] +
                        [head(f["name"] + (f", {f['unit']}" if f["unit"] else ""), col_w(f))
                         for f in cols], spacing=6)
        rows = [header, ft.Container(height=1, bgcolor=LINE)]
        for it in items:
            vals = core.display_values(db, it, cols)
            short = it["number"][len(b["number"]) + 1:] \
                if it["number"].startswith(b["number"] + ".") else it["number"]
            num = ft.Container(txt(short, 14, True, ACCENT), width=W_NUM,
                               on_click=self.on(self.open_item, it["id"]),
                               tooltip="Открыть карточку")
            stat = ft.Container(txt(it["status"], 11, max_lines=2,
                                    overflow=ft.TextOverflow.ELLIPSIS),
                                width=W_ST, bgcolor=db.status_color(it["status"]),
                                border_radius=6, padding=6,
                                on_click=self.on(self.change_status_screen, it["id"]))
            cells = [self.input_for(it, f, vals.get(f["name"], ""), width=col_w(f), compact=True)
                     for f in cols]
            rows.append(ft.Row([num, stat] + cells, spacing=6,
                               vertical_alignment=ft.CrossAxisAlignment.CENTER))
            rows.append(ft.Container(height=1, bgcolor=LINE))

        grid = ft.Row([ft.Column(rows, spacing=4)], scroll=ft.ScrollMode.AUTO)
        note = txt("Значение сохраняется при выходе из ячейки или Enter. "
                   "Номер — карточка изделия, статус — смена статуса. "
                   "В «Плане» графы закрыты.", 11, color=MUTED)
        return ft.ListView([
            ft.Row([chip(core.GROUP_TITLES.get(g, g), g == st["grp"], self.on(set_grp, g))
                    for g in groups], scroll=ft.ScrollMode.AUTO, spacing=6),
            card(grid, padding=8), note], spacing=10, expand=True)

    # ----------------------------------------------------- статус
    def change_status_screen(self, item_id):
        it = self.db.item(item_id)
        options = lc.choices(self.db, it["status"])

        def apply(new):
            new_clean = lc.clean(new)
            if lc.needs_password(it["status"], new_clean):
                # back/side переход: сначала пароль, потом смена
                self.ask_password(f"{it['number']}: «{it['status']}» → «{new_clean}»",
                                  lambda: self.do_status(item_id, new_clean, True))
            else:
                self.do_status(item_id, new_clean, False)
        self.choose("Статус", options, it["status"], apply)

    def do_status(self, item_id, new, password_ok):
        changed = lc.change_status(self.db, item_id, new,
                                   ask_password=(lambda _r: True) if password_ok else None)
        if changed:
            self.toast(f"Статус: {new}")

    # ----------------------------------------------------- удаление
    def delete_item(self, item_id):
        it = self.db.item(item_id)

        def do():
            self.db.delete_item(item_id)
            self.stack.pop()                 # уходим с карточки удалённого изделия
            self.toast(f"{it['number']} удалено")
        if it["status"] == lc.PLAN:          # как в настольной версии: план — без пароля
            do()
            self.render()
        else:
            self.ask_password(f"Удалить {it['number']} ({it['status']})?", do)

    # ----------------------------------------------------- история
    def open_history(self, number):
        def build():
            rows = []
            for r in self.db.history(number):
                change = f"{r['field']}: {r['old'] or '—'} → {r['new'] or '—'}" \
                    if (r["field"] or r["new"]) else ""
                rows.append(card(txt(f"{r['ts'][:16].replace('T', ' ')} · {r['action']}", 12, True),
                                 *( [txt(change, 12, color=MUTED)] if change else []),
                                 padding=10))
            return ft.ListView(rows or [txt("Записей нет", color=MUTED)], spacing=6, expand=True)
        self.push(f"История {number}", build)

    # ----------------------------------------------------- деление
    def open_split(self, item_id):
        db = self.db
        parent = db.item(item_id)
        allowed = [t for t, why in db.split_options(item_id) if not why]
        st = {"type": allowed[0], "n": max(2, len(db.part_labels(allowed[0]["id"]))),
              "date": datetime.now().strftime(tp_calc.DATE_FMT)}

        def plan():
            """Что получится (перенос логики окна деления из dialogs.py)."""
            t, n = st["type"], st["n"]
            d = tp_calc.parse_dt(st["date"])
            labels = db.part_labels(t["id"])
            if t["id"] == parent["type_id"]:             # распил в той же партии
                ini = [lb[0].upper() for lb in labels]
                suf = ini[:n] if labels and n <= len(labels) and len(set(ini[:n])) == n \
                    else [str(k + 1) for k in range(n)]
                names = [f"{parent['number']}.{s}" for s in suf]
                return None, names, "Распил — части остаются в партии заготовки"
            batch = f"{t['prefix']}{d:%d%m%Y}" if d else ""
            b = db.batch_by_number(batch)
            taken = {r["number"] for r in db.q("SELECT number FROM item WHERE batch_id=?",
                                               b["id"])} if b else set()
            names, k = [], 1
            while len(names) < n:
                if f"{batch}.{k:02d}" not in taken:
                    names.append(f"{batch}.{k:02d}")
                k += 1
            return batch, names, ("Части добавятся в партию " if b else "Новая партия ") + batch

        def do_split():
            if tp_calc.parse_dt(st["date"]) is None:
                self.toast("Дата деления не распознана")
                return
            batch, _names, _ = plan()
            ids = db.split_item(item_id, st["type"]["id"], batch, st["n"], split_date=st["date"])
            self.stack.pop()
            self.toast(f"Разделено на {len(ids)} шт.")
            self.render()

        def build():
            def set_(key, value):
                st[key] = value
                self.render()
            date_tf = ft.TextField(label="Дата деления", value=st["date"], dense=True,
                                   hint_text="дд.мм.гггг", bgcolor=CARD)

            def on_date(e):
                st["date"] = e.control.value
                self.render()
            date_tf.on_blur = lambda e: self.safe(on_date, e)
            date_tf.on_submit = lambda e: self.safe(on_date, e)
            try:
                _b, names, head = plan()
                preview = txt(head + ":\n" + ", ".join(names), 13)
            except Exception:                              # noqa: BLE001 — дата ещё не введена
                preview = txt("Проверьте дату", 13, color=DANGER)
            return ft.ListView([
                section("На какой тип"),
                ft.Row([chip(t["name"], t["id"] == st["type"]["id"], self.on(set_, "type", t))
                        for t in allowed], wrap=True, spacing=6),
                section("Сколько частей"),
                ft.Row([chip(str(n), n == st["n"], self.on(set_, "n", n)) for n in range(2, 7)],
                       spacing=6),
                date_tf,
                card(preview, txt("Дата заливки и марка переходят от предка, "
                                  "массы вводятся у каждой части.", 12, color=MUTED)),
                button("⑂ Разделить", self.on(do_split), "primary"),
            ], spacing=10, expand=True)
        self.push(f"Деление {parent['number']}", build)

    # ================================================ ЭКРАН: НОВАЯ ПАРТИЯ
    def screen_new_batch(self):
        db = self.db
        if not hasattr(self, "nb"):
            self.nb = {"type_id": self.type_id,
                       "date": datetime.now().strftime(tp_calc.DATE_FMT),
                       "time": db.get_setting("plan_time", "09:00") or "09:00",
                       "count": "2", "cure": db.get_setting("plan_cure", "150") or "150",
                       "recipe": "", "number": None}
        nb = self.nb
        t = db.type_row(nb["type_id"])
        start = tp_calc.parse_dt(f"{nb['date']} {nb['time']}")
        auto_number = f"{t['prefix']}{start:%d%m%Y}" if start else ""
        number = nb["number"] or auto_number

        def setv(key, value, rerender=True):
            nb[key] = value
            if key in ("type_id", "date"):
                nb["number"] = None                    # номер снова считается сам
            if rerender:
                self.render()

        def tf(label, key, kb=ft.KeyboardType.TEXT, hint=None, value=None):
            f = ft.TextField(label=label, value=value if value is not None else nb[key],
                             keyboard_type=kb, hint_text=hint, dense=True, bgcolor=CARD,
                             expand=True)
            f.on_blur = lambda e: self.safe(setv, key, e.control.value)
            f.on_submit = lambda e: self.safe(setv, key, e.control.value)
            return f

        # предпросмотр плана ТП
        if start is None:
            preview = [txt("Дата/время начала ТП не распознаны", 13, color=DANGER)]
        else:
            cure = core.to_float(nb["cure"]) or 150.0
            p = tp_calc.plan(start, t["tp_hours"], t["cure_min"], t["cure_max"], target=cure)
            preview = [txt(f"Конец ТП / начало отверждения: {tp_calc.fmt_dt(p.cure_start)}", 13),
                       txt(f"Снятие: {tp_calc.fmt_dt(p.cure_end)}  ({p.cure_hours:g} ч)", 13)]
            if p.extended:
                preview.append(txt("⚠ Снятие попадает на нерабочее время — отверждение "
                                   f"удлинится до {p.cure_hours:g} ч.", 12, color=DANGER))
            if start.weekday() not in tp_calc.WORK_DAYS:
                preview.append(txt("⚠ Начало ТП приходится на выходной.", 12, color=DANGER))

        def create():
            n = int(core.to_float(nb["count"]) or 0)
            if start is None or n < 1:
                self.toast("Проверьте дату, время и число изделий")
                return
            if db.batch_by_number(number):
                self.toast(f"Партия {number} уже есть")
                return
            _bid, ids = db.create_batch(
                t["id"], number, tp_calc.fmt_dt(start), recipe=nb["recipe"], n_items=n,
                values={"Дата заливки": start.strftime(tp_calc.DATE_FMT)},
                cure_hours=core.to_float(nb["cure"]) or 150.0)
            db.set_setting("plan_time", nb["time"])
            self.toast(f"Партия {number}: {len(ids)} изд. в плане")
            del self.nb
            self.type_id = t["id"]
            self.set_tab("list")

        recipes = [""] + db.ref_names("марка")
        return ft.ListView([
            self.type_chips(lambda tid: setv("type_id", tid), nb["type_id"]),
            ft.Row([tf("Дата начала ТП", "date", hint="дд.мм.гггг"),
                    tf("Время", "time", hint="чч:мм")]),
            ft.Row([tf("Изделий", "count", ft.KeyboardType.NUMBER),
                    tf("Отверждение, ч", "cure", ft.KeyboardType.NUMBER)]),
            ft.Container(ft.Row([txt("Марка", 13, color=MUTED, expand=True),
                                 txt((nb["recipe"] or "выбрать") + "  ›", 14, color=ACCENT)]),
                         bgcolor=CARD, border_radius=8, padding=12,
                         on_click=self.on(self.choose, "Марка", recipes, nb["recipe"],
                                          lambda v: setv("recipe", v, False))),
            ft.Row([tf("Номер партии", "number", value=number)]),
            card(*preview),
            button("Создать партию", self.on(create), "primary"),
        ], spacing=10, expand=True)

    # ================================================== ЭКРАН: СТАТИСТИКА
    def screen_stats(self):
        db = self.db
        fields = [f for f in db.fields(self.type_id) if f["data_type"] == "число"] \
            if self.type_id else []
        names = [f["name"] for f in fields]
        if self.stats_param not in names:
            self.stats_param = "Отверждение, часов" if "Отверждение, часов" in names \
                else (names[0] if names else None)
        since = datetime.now() - timedelta(days=self.stats_days) if self.stats_days else None

        # точки: (дата, значение, изделие)
        points, statuses = [], {}
        for it in db.items(self.type_id):
            vals = core.display_values(db, it, fields) if fields else {}
            d = core.item_date(db, it)
            if since and (d is None or d < since):
                continue
            statuses[it["status"]] = statuses.get(it["status"], 0) + 1
            v = core.to_float(vals.get(self.stats_param)) if self.stats_param else None
            if d and v is not None:
                points.append((d, v, it))

        def set_days(d):
            self.stats_days = d
            self.render()

        def set_type(tid):
            self.type_id = tid
            self.render()

        parts = [self.type_chips(set_type, self.type_id),
                 ft.Row([chip(lbl, d == self.stats_days, self.on(set_days, d))
                         for lbl, d in (("30 дн", 30), ("90 дн", 90), ("Год", 365), ("Всё", 0))],
                        spacing=6)]
        if self.stats_param:
            parts.append(ft.Container(
                ft.Row([txt("Параметр", 13, color=MUTED, expand=True),
                        txt(self.stats_param + "  ›", 14, color=ACCENT)]),
                bgcolor=CARD, border_radius=8, padding=12,
                on_click=self.on(self.choose, "Параметр", names, self.stats_param,
                                 lambda v: setattr(self, "stats_param", v))))
        parts.append(self.summary_card(points))
        parts.append(card(section(f"{self.stats_param or ''} по датам"), self.scatter(points)))
        parts.append(card(section("Статусы"), *self.status_bars(statuses)))
        parts.append(card(section("Последние партии: ТП и отверждение"), self.gantt()))
        return ft.ListView(parts, spacing=10, expand=True)

    def summary_card(self, points):
        vs = [p[1] for p in points]
        if not vs:
            return card(txt("Нет данных за период", color=MUTED))
        mean = sum(vs) / len(vs)
        sd = (sum((v - mean) ** 2 for v in vs) / (len(vs) - 1)) ** 0.5 if len(vs) > 1 else 0

        def cell(lbl, v):
            return ft.Column([txt(v, 18, True), txt(lbl, 11, color=MUTED)],
                             horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=0)
        return card(ft.Row([cell("N", str(len(vs))), cell("Среднее", f"{mean:.4g}"),
                            cell("σ", f"{sd:.3g}"), cell("Мин", f"{min(vs):g}"),
                            cell("Макс", f"{max(vs):g}")],
                           alignment=ft.MainAxisAlignment.SPACE_AROUND))

    def plot_width(self):
        w = getattr(self.page, "width", None) or 400
        return max(260, w - 24 - 24 - 40)        # минус отступы экрана, карточки и подписи оси

    def scatter(self, points):
        """Точечный график из позиционированных кружков в Stack.
        Тап по точке — карточка изделия; подсказка — номер, дата, значение."""
        if not points:
            return txt("Нет точек", color=MUTED)
        W, H, R = self.plot_width(), 180, 5
        d0, d1 = min(p[0] for p in points), max(p[0] for p in points)
        v0, v1 = min(p[1] for p in points), max(p[1] for p in points)
        span_d = max((d1 - d0).total_seconds(), 1)
        pad = (v1 - v0) * 0.1 or 1
        v0, v1 = v0 - pad, v1 + pad
        x = lambda d: (d - d0).total_seconds() / span_d * (W - 2 * R)
        y = lambda v: (1 - (v - v0) / (v1 - v0)) * (H - 2 * R)
        layers = []
        for k in range(4):                                   # сетка и подписи оси Y
            val = v0 + (v1 - v0) * k / 3
            layers.append(ft.Container(height=1, bgcolor=LINE, left=0, right=0, top=y(val) + R))
        mean = sum(p[1] for p in points) / len(points)
        layers.append(ft.Container(height=1, bgcolor="#F59E0B", left=0, right=0, top=y(mean) + R,
                                   tooltip=f"среднее {mean:.4g}"))
        for d, v, it in points:
            layers.append(ft.Container(
                width=2 * R, height=2 * R, border_radius=R, left=x(d), top=y(v),
                bgcolor=DOT.get(it["status"], "#546E7A"),
                tooltip=f"{it['number']}\n{d:%d.%m.%Y}: {v:g}\n{it['status']}",
                on_click=self.on(self.open_item, it["id"])))
        axis = ft.Column([txt(f"{v1:.4g}", 10, color=MUTED),
                          ft.Container(expand=True),
                          txt(f"{v0:.4g}", 10, color=MUTED)], width=36, height=H)
        plot = ft.Stack(layers, width=W, height=H)
        dates = ft.Row([txt(f"{d0:%d.%m.%y}", 10, color=MUTED),
                        txt(f"{d1:%d.%m.%y}", 10, color=MUTED)],
                       alignment=ft.MainAxisAlignment.SPACE_BETWEEN, width=W)
        legend = ft.Row([ft.Row([ft.Container(width=10, height=10, border_radius=5,
                                              bgcolor=DOT.get(s, "#546E7A")), txt(s, 10, color=MUTED)],
                                spacing=4)
                         for s in sorted({p[2]["status"] for p in points})], wrap=True, spacing=10)
        return ft.Column([ft.Row([axis, plot], spacing=4, vertical_alignment=ft.CrossAxisAlignment.START),
                          ft.Row([ft.Container(width=40), dates], spacing=0), legend], spacing=4)

    def status_bars(self, statuses):
        if not statuses:
            return [txt("Нет изделий за период", color=MUTED)]
        top = max(statuses.values())
        order = [s["name"] for s in self.db.statuses()]
        rows = []
        for name in sorted(statuses, key=lambda s: order.index(s) if s in order else 99):
            n = statuses[name]
            rows.append(ft.Row([
                txt(name, 12, width=120, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                ft.Container(height=14, width=max(4, (self.plot_width() - 130) * n / top),
                             bgcolor=DOT.get(name, "#546E7A"), border_radius=4),
                txt(str(n), 12, True)], spacing=6))
        return rows

    def gantt(self, n_batches=8):
        """Полосы последних партий: тонкая часть — ТП, толстая — отверждение;
        вертикальная линия — сейчас."""
        db = self.db
        rows = []
        for b in sorted(db.batches(self.type_id), key=lambda b: b["id"], reverse=True)[:n_batches]:
            items = db.items(batch_id=b["id"])
            if not items:
                continue
            p = core.item_plan(db, items[0])
            if p:
                rows.append((b, p))
        if not rows:
            return txt("Нет партий", color=MUTED)
        now = datetime.now()
        t0 = min(p.tp_start for _, p in rows)
        t1 = max(max(p.cure_end for _, p in rows), now)
        span = max((t1 - t0).total_seconds(), 1)
        W = self.plot_width() + 40
        x = lambda d: (d - t0).total_seconds() / span * W
        lines = []
        for b, p in reversed(rows):
            bars = ft.Stack([
                ft.Container(height=6, bgcolor="#F9A825", left=x(p.tp_start), top=7,
                             width=max(2, x(p.cure_start) - x(p.tp_start)), border_radius=3,
                             tooltip=f"ТП с {tp_calc.fmt_dt(p.tp_start)}"),
                ft.Container(height=14, bgcolor="#E57373" if p.extended else "#64B5F6",
                             left=x(p.cure_start), top=3,
                             width=max(2, x(p.cure_end) - x(p.cure_start)), border_radius=4,
                             tooltip=f"Отверждение до {tp_calc.fmt_dt(p.cure_end)} ({p.cure_hours:g} ч)"),
                ft.Container(width=1, height=20, bgcolor=DANGER, left=x(now), top=0),
            ], width=W, height=20)
            lines.append(ft.Column([txt(b["number"], 11, color=MUTED), bars], spacing=0))
        lines.append(ft.Row([txt(f"{t0:%d.%m}", 10, color=MUTED), txt("сейчас — красная линия", 10, color=MUTED),
                             txt(f"{t1:%d.%m}", 10, color=MUTED)],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN, width=W))
        return ft.Column(lines, spacing=4)


def main(page: ft.Page):
    App(page)


if __name__ == "__main__":
    if hasattr(ft, "run"):
        ft.run(main)
    else:
        ft.app(target=main)
