# -*- coding: utf-8 -*-
"""
Общая БД учёта изделий (SQLite, один файл).

Модель:
    item_type   - тип изделия (проект) и шаблон ТП;
    type_field  - колонки типа, задаются в редакторе при создании типа;
    batch       - партия, задаёт начало ТП;
    item        - изделие = членение партии (.01, .02 ...), связь деления parent_id;
    item_value  - значения колонок изделия (одна строка = одна ячейка);
    status      - справочник статусов и цветов;
    audit_log   - журнал изменений.

Синхронизация (см. sync.py). У каждой записи:
    uid         - уникальный код, одинаковый во всех копиях базы;
    updated_at  - момент последнего изменения (UTC, мс);
    updated_by  - компьютер/пользователь;
    deleted     - мягкое удаление: запись остаётся, чтобы удаление «доехало»
                  до других копий, а не воскресло при слиянии.
Внутренние id - локальные для каждой копии, при слиянии пересчитываются по uid.
"""

import getpass
import hashlib
import shutil
import socket
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from paths import app_path

DB_PATH = app_path("app_data", "registry.sqlite")

# имя, цвет плитки/строки, итоговый (1) или «в наличии» (0)
DEFAULT_STATUSES = [
    # этапы (v3): План -> В работе -> Отверждение -> В наличии / Брак
    ("План",               "#EAF1FB", 0),
    ("В работе",           "#FFF2CC", 0),
    ("Отверждение",        "#DDEBF7", 0),
    ("В наличии",          "#FFFFFF", 0),
    ("Идёт на Лунь",       "#BDD7EE", 1),
    ("Успешно отработал",  "#C6E0B4", 1),
    ("Тест",               "#F8CBAD", 1),
    ("Брак",               "#BFBFBF", 1),
    ("Разделено",          "#D9D2E9", 1),
    ("Авария",             "#FF8080", 1),     # аварийный запуск: взрыв, детонация, нештатная работа
    ("Утилизирован",       "#D9C3A5", 1),
    # исходы применения - одни для всех изделий (вкладка «Применение» -> «Исход»)
    ("Отгружено",          "#D0E0E3", 1),     # серия: отгружено, итог пока неизвестен
    ("Стенд — успешно",    "#C6E0B4", 1),
    ("ЛИ — успешно",       "#A9D08E", 1),
]
# статусы, сведённые в общий набор (v3b): старое -> новое
MERGED_STATUSES = {"ЛИ — детонация": "Авария", "Стенд — нештатно": "Авария",
                   "Использован": "Отгружено", "Успешно отработал": None}

# аварийный запуск - по словам в любой графе изделия
EMERGENCY_RE = r"взрыв|детонац|нештатн|авари|разрушени[ея] корпус|прогар"

# «марка» и «ответственный» - выпадающие списки из справочников (таблица ref)
FIELD_TYPES = ["текст", "число", "дата", "дата-время", "список", "марка", "ответственный",
               "руководитель"]

# вкладки нижней таблицы; «доп» - скрытые графы (ПКМ -> Расширенные параметры)
GROUPS = ["до", "после", "сборка", "применение", "доп"]
GROUP_TITLES = {"до": "До отверждения", "после": "После отверждения", "сборка": "Сборка",
                "применение": "Применение", "доп": "Доп. (скрыто)"}

DEFAULT_RECIPES = [f"НЕВА-3.{i}" for i in range(1, 9)] + ["НЕВА-KCl"]
DEFAULT_TEMPERATURE = "85"
NOMINAL_MASS = {"Паркер": 1264, "Подельник": 2066}


def guess_group(name: str) -> str:
    n = name.lower()
    if n.startswith("температур"):
        return "доп"
    if n.startswith(("ответствен", "марка", "дата заливки", "начало отвержд", "позиция",
                     "масса корпуса", "масса оснастки", "первичный")):
        return "до"
    if n.startswith(("конец отвержд", "отверждение", "масса", "%")):
        return "после"
    if n.startswith(("дата отгруз", "дата испыт", "примечан", "расширен")):
        return "применение"
    return "сборка"

# колонки, которые программа считает сама от начала ТП
CALC_FIELDS = {"cure_start": "Начало отверждения",
               "cure_end": "Конец отверждения",
               "cure_hours": "Отверждение, часов",
               "pct_nominal": "% от расчётного",        # масса топлива / номинал * 100
               "pct_short": "% итогового недовеса"}     # 100 - % от расчётного

SYNC_COLS = ("uid TEXT, updated_at TEXT DEFAULT '', updated_by TEXT DEFAULT '', "
             "deleted INTEGER DEFAULT 0")

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS item_type(
    id INTEGER PRIMARY KEY, name TEXT, prefix TEXT,
    tp_hours REAL DEFAULT 8, cure_min REAL DEFAULT 140, cure_max REAL DEFAULT 150,
    nominal_mass REAL, split_into TEXT DEFAULT '', part_labels TEXT DEFAULT '',
    {SYNC_COLS});
CREATE TABLE IF NOT EXISTS type_field(
    id INTEGER PRIMARY KEY, type_id INTEGER REFERENCES item_type(id),
    name TEXT, data_type TEXT DEFAULT 'текст', unit TEXT DEFAULT '',
    choices TEXT DEFAULT '', calc TEXT DEFAULT '', on_tile INTEGER DEFAULT 0,
    ord INTEGER DEFAULT 0, grp TEXT DEFAULT '', {SYNC_COLS});
CREATE TABLE IF NOT EXISTS ref(
    id INTEGER PRIMARY KEY, kind TEXT, name TEXT, ord INTEGER DEFAULT 0, num REAL, {SYNC_COLS});
CREATE TABLE IF NOT EXISTS batch(
    id INTEGER PRIMARY KEY, type_id INTEGER REFERENCES item_type(id),
    number TEXT, tp_start TEXT, recipe TEXT DEFAULT '', notes TEXT DEFAULT '',
    cure_hours REAL, {SYNC_COLS});
CREATE TABLE IF NOT EXISTS item(
    id INTEGER PRIMARY KEY, batch_id INTEGER REFERENCES batch(id),
    type_id INTEGER REFERENCES item_type(id), number TEXT,
    status TEXT DEFAULT 'В наличии', in_work INTEGER DEFAULT 0,
    parent_id INTEGER REFERENCES item(id), created TEXT,
    tp_start TEXT DEFAULT '', cure_start TEXT DEFAULT '', cure_end TEXT DEFAULT '', {SYNC_COLS});
CREATE TABLE IF NOT EXISTS item_value(
    item_id INTEGER REFERENCES item(id),
    field_id INTEGER REFERENCES type_field(id),
    value TEXT, {SYNC_COLS}, PRIMARY KEY(item_id, field_id));
CREATE TABLE IF NOT EXISTS status(
    name TEXT PRIMARY KEY, color TEXT, final INTEGER, ord INTEGER, {SYNC_COLS});
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS audit_log(
    id INTEGER PRIMARY KEY, ts TEXT, action TEXT, target TEXT,
    field TEXT, old TEXT, new TEXT, {SYNC_COLS});
"""

SYNC_TABLES = ["status", "ref", "item_type", "type_field", "batch", "item", "item_value",
               "audit_log"]

# Настройки, которые едут вместе с базой (остальные - локальные для компьютера)
SHARED_SETTINGS = ("password",)


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def new_uid() -> str:
    return uuid.uuid4().hex


def who() -> str:
    try:
        return f"{getpass.getuser()}@{socket.gethostname()}"
    except Exception:
        return socket.gethostname()


def _hash(password: str) -> str:
    return hashlib.sha256(("registry:" + password).encode()).hexdigest()


class Database:

    def __init__(self, path: str = DB_PATH, backup=True):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        if backup and Path(path).exists():          # резервная копия при запуске
            shutil.copy2(path, self.path + ".bak")
        self.con = sqlite3.connect(self.path)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(SCHEMA)
        self._migrate()
        self.me = who()
        if not self.one("SELECT 1 FROM status"):
            for i, (name, color, final) in enumerate(DEFAULT_STATUSES):
                self._insert("status", name=name, color=color, final=final, ord=i)
        if self.get_setting("password") is None:
            self.set_setting("password", _hash("1234"))
        if self.get_setting("fix_negative_mass") is None:
            self.fix_negative_masses()
            self.set_setting("fix_negative_mass", "1")
        self.upgrade_v2()
        self.review_statuses()
        if self.get_setting("review_outcomes"):
            self.review_parker_flight()
        if self.get_setting("review_outcomes"):
            self.review_v3()
            self.review_v3b()
        self.review_v4()
        self.review_v4b()
        self.con.commit()

    # ----------------------------------------------------------- версия 2
    def upgrade_v2(self):
        """
        Доводит базу до v2 (повторный вызов ничего не меняет):
        вкладки граф, справочники марок/ответственных, графа «Марка» у всех типов,
        «Позиция» (верх/низ) у Луня, расчётные проценты, номинальная масса,
        температура 85 по умолчанию; марка и позиция переносятся из «Примечания».
        """
        import re
        if not self.one("SELECT 1 FROM ref WHERE kind='марка'"):
            for i, name in enumerate(DEFAULT_RECIPES):
                self._insert("ref", kind="марка", name=name, ord=i)
        people = {r["value"].strip() for r in self.q(
            "SELECT v.value FROM item_value v JOIN type_field f ON f.id=v.field_id"
            " WHERE f.name='Ответственный' AND v.value<>''")}
        known = {r["name"] for r in self.refs("ответственный")}
        for i, name in enumerate(sorted(people - known)):
            self._insert("ref", kind="ответственный", name=name, ord=len(known) + i)

        for t in self.types():
            if t["nominal_mass"] is None and t["name"] in NOMINAL_MASS:
                self._update("item_type", "id=?", (t["id"],), nominal_mass=NOMINAL_MASS[t["name"]])
            fields = {f["name"]: f for f in self.fields(t["id"])}
            want = {"Марка": dict(data_type="марка", grp="до", ord=-2),
                    "Ответственный": dict(data_type="ответственный", grp="до")}
            # деление по шаблону: один раз проставляем то, что уже было на практике
            if self.get_setting("split_defaults") is None and not t["split_into"] \
                    and not t["part_labels"]:
                preset = {"Подельник": ("Лунь", ""), "Лунь": ("Лунь", "Верх;Низ")}.get(t["name"])
                if preset:
                    self._update("item_type", "id=?", (t["id"],), split_into=preset[0],
                                 part_labels=preset[1])
                    t = self.type_row(t["id"])
            if t["part_labels"]:                      # части при делении -> графа «Позиция»
                want["Позиция"] = dict(data_type="список", choices=t["part_labels"],
                                       grp="до", ord=-1)
            for name, cols in want.items():
                if name not in fields:
                    self._insert("type_field", type_id=t["id"], name=name, **cols)
                elif any(fields[name][k] != v for k, v in cols.items() if k != "ord"):
                    self._update("type_field", "id=?", (fields[name]["id"],),
                                 **{k: v for k, v in cols.items() if k != "ord"})
            for f in self.fields(t["id"]):
                changes = {}
                if not f["grp"]:
                    changes["grp"] = guess_group(f["name"])
                calc = next((k for k, v in CALC_FIELDS.items() if v == f["name"]), "")
                if calc and f["calc"] != calc:
                    changes.update(calc=calc, data_type="число" if calc.startswith("pct")
                                   or calc == "cure_hours" else f["data_type"])
                if f["name"] == "Тип корпуса" and f["data_type"] == "текст":
                    seen = sorted({r["value"].strip() for r in self.q(
                        "SELECT value FROM item_value WHERE field_id=? AND value<>''", f["id"])})
                    changes.update(data_type="список", choices=";".join(seen))
                if changes:
                    self._update("type_field", "id=?", (f["id"],), **changes)

            # значения: марка и позиция из примечания, температура по умолчанию,
            # дата заливки потомка (Лунь) - от родителя
            for it in self.items(type_id=t["id"]):
                vals = self.values(it["id"])
                if it["parent_id"] and not vals.get("Дата заливки"):
                    pv = self.values(it["parent_id"]).get("Дата заливки")
                    if pv:
                        self.set_value(it["id"], "Дата заливки", pv, commit=False, log=False)
                        vals["Дата заливки"] = pv
                note = vals.get("Примечание", "") or ""
                if not vals.get("Марка"):
                    m = re.search(r"НЕВА[-\s]?(?:KCl|[\d.]*\d)", note, re.I)
                    batch = self.batch(it["batch_id"])
                    recipe = m.group(0).replace(" ", "-") if m else (batch["recipe"] or "")
                    if not m and "kcl" in note.lower():
                        recipe = "НЕВА-KCl"
                    if recipe:
                        self.set_value(it["id"], "Марка", recipe, commit=False, log=False)
                if t["part_labels"] and not vals.get("Позиция") and \
                        note.strip() in t["part_labels"].split(";"):
                    self.set_value(it["id"], "Позиция", note.strip(), commit=False, log=False)
                    self.set_value(it["id"], "Примечание", "", commit=False, log=False)
                if "Температура" in vals or self.field(t["id"], "Температура"):
                    if not vals.get("Температура"):
                        self.set_value(it["id"], "Температура", DEFAULT_TEMPERATURE,
                                       commit=False, log=False)
        if self.get_setting("split_defaults") is None and self.types():
            self.set_setting("split_defaults", "1")
        self.con.commit()

    def split_targets(self, type_id):
        """Типы, на которые по шаблону делится изделие этого типа."""
        t = self.type_row(type_id)
        names = [n.strip() for n in (t["split_into"] or "").split(",") if n.strip()]
        return [r for r in (self.type_by_name(n) for n in names) if r]

    def split_options(self, item_id):
        """Куда можно разделить изделие: [(тип, причина_запрета или "")].
        Нельзя: уже разделено; изделие выбыло или ещё не отверждено;
        делить часть на тот же тип (Лунь, полученную делением, - снова на Лунь)."""
        it = self.item(item_id)
        out = []
        status = it["status"]
        common = ""
        kids = self.children(item_id)
        if status == "Разделено" or kids:          # есть части - повторно не делится
            common = "уже разделено" + (f" на {len(kids)} шт." if kids else "")
        elif status in ("План", "В работе", "Отверждение"):
            common = "ещё не отверждено"
        elif status in ("Брак", "Авария", "Утилизирован", "Отгружено", "ЛИ — успешно",
                        "Стенд — успешно"):
            common = f"изделие выбыло ({status})"
        for t in self.split_targets(it["type_id"]):
            why = common
            if not why and t["id"] == it["type_id"] and it["parent_id"]:
                why = "уже часть деления - на тот же тип не делится"
            out.append((t, why))
        return out

    def part_labels(self, type_id):
        t = self.type_row(type_id)
        return [x.strip() for x in (t["part_labels"] or "").split(";") if x.strip()]

    def review_statuses(self):
        """
        Один раз (и после импорта): статусы по записям из книги.
          * новые статусы «Авария», «Утилизирован», «Использован» - добавить, если их нет;
          * аварийные запуски (взрыв, детонация, нештатная работа) -> «Авария»;
          * Паркер «В наличии» с заливкой до 31.07.2025 - по комментариям:
            утилизирован / стенд или ЛИ успешно / собран (в ходу).
        Правки помечаются временем и уходят на Диск при синхронизации.
        """
        import re
        have = {s["name"] for s in self.q("SELECT name FROM status")}
        for i, (name, color, final) in enumerate(DEFAULT_STATUSES):
            if name not in have:
                self._insert("status", name=name, color=color, final=final, ord=i)
        if self.get_setting("review_2025") or not self.types():
            self.con.commit()
            return
        emergency = re.compile(EMERGENCY_RE, re.I)
        border = datetime(2025, 7, 31)
        changed = []
        for t in self.types():
            for it in self.items(type_id=t["id"]):
                vals = self.values(it["id"])
                text = " | ".join(v for v in vals.values() if v)
                new = None
                if emergency.search(text):
                    new = "Авария"
                elif t["name"] == "Паркер" and it["status"] == "В наличии":
                    pour = None
                    for fmt in ("%d.%m.%Y", "%d.%m.%Y %H:%M"):
                        try:
                            pour = datetime.strptime(vals.get("Дата заливки", ""), fmt)
                            break
                        except ValueError:
                            pass
                    if pour and pour <= border:
                        low = text.lower()
                        if "утилиз" in low or "трещин" in low or "недовес" in low:
                            new = "Утилизирован"
                        elif "успешно" in low or "нормально" in low or "летные" in low \
                                or "лётные" in low:
                            new = "Успешно отработал"
                        else:                        # собран, собран с ГГ и т.п.
                            new = "Использован"
                if new and new != it["status"]:
                    self._update("item", "id=?", (it["id"],), status=new)
                    self.log("статус (по записям книги)", it["number"], "status", it["status"], new)
                    changed.append((it["number"], it["status"], new))
        self.set_setting("review_2025", "1")
        self.con.commit()
        changed += self.review_outcomes()
        return changed

    def review_outcomes(self):
        """Один раз: «Успешно отработал» / «Авария» -> стенд или ЛИ по записям."""
        if self.get_setting("review_outcomes"):
            return []
        changed = []
        for it in self.q("SELECT * FROM item WHERE deleted=0 AND status IN "
                         "('Успешно отработал', 'Авария')"):
            low = " | ".join(v for v in self.values(it["id"]).values() if v).lower()
            stand = "стенд" in low
            flight = "летн" in low or "лётн" in low or "ли " in low + " " or "ли детонац" in low
            new = None
            if it["status"] == "Успешно отработал":
                new = "Стенд — успешно" if stand and not flight else \
                      "ЛИ — успешно" if flight and not stand else None
            else:
                if "детонац" in low:
                    new = "ЛИ — детонация"
                elif stand or "нештатн" in low:
                    new = "Стенд — нештатно"
            if new:
                self._update("item", "id=?", (it["id"],), status=new)
                self.log("статус (по записям книги)", it["number"], "status", it["status"], new)
                changed.append((it["number"], it["status"], new))
        self.set_setting("review_outcomes", "1")
        self.con.commit()
        return changed + self.review_parker_flight()

    def review_v3(self):
        """
        Один раз (v3): статусы по этапам.
          * «Успешно отработал»: Подельник -> «Стенд — успешно» (огневые на стенде),
            прочие -> «ЛИ — успешно»; сам статус убирается из списка;
          * «В наличии» с началом ТП в будущем -> «План»; идёт ТП -> «В работе»;
            идёт отверждение -> «Отверждение» (моменты - из расчёта партии);
          * минимум отверждения марок - 140 ч, если не задан.
        """
        if self.get_setting("review_v3"):
            return
        import tp_calc
        for r in self.refs("марка"):
            if r["num"] is None:
                self._update("ref", "id=?", (r["id"],), num=140.0)
        for it in self.q("SELECT * FROM item WHERE deleted=0 AND status='Успешно отработал'"):
            t = self.type_row(it["type_id"])
            new = "Стенд — успешно" if t["name"] == "Подельник" else "ЛИ — успешно"
            self._update("item", "id=?", (it["id"],), status=new)
            self.log("статус (v3)", it["number"], "status", it["status"], new)
        self.con.execute("UPDATE status SET deleted=1, updated_at=? WHERE name='Успешно отработал'",
                         (now_utc(),))
        moment = datetime.now()
        for it in self.q("SELECT * FROM item WHERE deleted=0 AND status='В наличии'"):
            batch, t = self.batch(it["batch_id"]), self.type_row(it["type_id"])
            start = tp_calc.parse_dt(batch["tp_start"])
            if not start:
                continue
            p = tp_calc.plan(start, t["tp_hours"], t["cure_min"], t["cure_max"],
                             target=batch["cure_hours"])
            if moment < p.tp_start:
                new, times = "План", {}
            elif moment < p.cure_start:
                new, times = "В работе", {"tp_start": tp_calc.fmt_dt(p.tp_start)}
            elif moment < p.cure_end:
                vals = self.values(it["id"])
                c0 = tp_calc.parse_dt(vals.get("Начало отверждения")) or p.cure_start
                c1 = tp_calc.parse_dt(vals.get("Конец отверждения")) or p.cure_end
                new = "Отверждение"
                times = {"tp_start": tp_calc.fmt_dt(p.tp_start), "cure_start": tp_calc.fmt_dt(c0),
                         "cure_end": tp_calc.fmt_dt(c1)}
            else:
                continue
            self._update("item", "id=?", (it["id"],), status=new, **times)
            self.log("статус (v3)", it["number"], "status", it["status"], new)
        self.set_setting("review_v3", "1")
        self.con.commit()

    def review_v4(self):
        """Один раз: графа «Руководитель смены» (вкладка «До отверждения») у всех типов."""
        if self.get_setting("review_v4"):
            return
        for t in self.types():
            names = [f["name"] for f in self.fields(t["id"])]
            if "Руководитель смены" not in names:
                order = max([f["ord"] or 0 for f in self.fields(t["id"])] or [0]) + 1
                self._insert("type_field", type_id=t["id"], name="Руководитель смены",
                             grp="до", data_type="руководитель", unit="", choices="",
                             calc="", on_tile=0, ord=order)
        self.set_setting("review_v4", "1")
        self.con.commit()

    def review_v4b(self):
        """Один раз: «Руководитель смены» - перед «Ответственным»."""
        if self.get_setting("review_v4b"):
            return
        for t in self.types():
            fields = list(self.fields(t["id"]))
            names = [f["name"] for f in fields]
            if "Руководитель смены" in names and "Ответственный" in names:
                boss = fields.pop(names.index("Руководитель смены"))
                k = [f["name"] for f in fields].index("Ответственный")
                fields.insert(k, boss)
                for order, f in enumerate(fields):
                    self._update("type_field", "id=?", (f["id"],), ord=order)
        self.set_setting("review_v4b", "1")
        self.con.commit()

    def review_v3b(self):
        """Один раз: детальные исходы сводятся в общий набор (ЛИ / стенд / брак /
        авария / утилизация / отгружено); подробности остаются в журнале и комментариях."""
        if self.get_setting("review_v3b"):
            return
        for old, new in MERGED_STATUSES.items():
            if new:
                for it in self.q("SELECT * FROM item WHERE deleted=0 AND status=?", old):
                    self._update("item", "id=?", (it["id"],), status=new)
                    self.log("статус (общий набор исходов)", it["number"], "status", old, new)
            self.con.execute("UPDATE status SET deleted=1, updated_at=? WHERE name=?",
                             (now_utc(), old))
        self.set_setting("review_v3b", "1")
        self.con.commit()

    def review_parker_flight(self):
        """Один раз: у Паркера «Успешно отработал» = «ЛИ — успешно» (стенд уже выделен)."""
        if self.get_setting("review_parker_li"):
            return []
        t = self.type_by_name("Паркер")
        changed = []
        if t:
            for it in self.q("SELECT * FROM item WHERE deleted=0 AND type_id=? AND "
                             "status='Успешно отработал'", t["id"]):
                self._update("item", "id=?", (it["id"],), status="ЛИ — успешно")
                self.log("статус (Паркер: ЛИ)", it["number"], "status", it["status"], "ЛИ — успешно")
                changed.append(it["number"])
        self.set_setting("review_parker_li", "1")
        self.con.commit()
        return changed

    # ---------------------------------------------------------- справочники
    def refs(self, kind):
        return self.q("SELECT * FROM ref WHERE kind=? AND deleted=0 ORDER BY ord, name", kind)

    def ref_names(self, kind):
        return [r["name"] for r in self.refs(kind)]

    def save_refs(self, kind, names, nums=None):
        """Полная замена списка справочника (порядок = порядок в списке).
        nums - числовой параметр (для марок - минимум отверждения, ч)."""
        nums = nums or {}
        current = {r["name"]: r for r in self.refs(kind)}
        for i, name in enumerate(n.strip() for n in names):
            if not name:
                continue
            num = nums.get(name)
            if name in current:
                row = current[name]
                if row["ord"] != i or (num is not None and row["num"] != num):
                    self._update("ref", "id=?", (row["id"],), ord=i,
                                 **({"num": num} if num is not None else {}))
            else:
                old = self.one("SELECT * FROM ref WHERE kind=? AND name=?", kind, name)
                if old:
                    self._update("ref", "id=?", (old["id"],), deleted=0, ord=i,
                                 **({"num": num} if num is not None else {}))
                else:
                    self._insert("ref", kind=kind, name=name, ord=i, num=num)
        keep = {n.strip() for n in names}
        for name, r in current.items():
            if name not in keep:
                self._update("ref", "id=?", (r["id"],), deleted=1)
        self.log("справочник", kind, "", "", ", ".join(n for n in names if n.strip()))
        self.con.commit()

    def field(self, type_id, name):
        return self.one("SELECT * FROM type_field WHERE type_id=? AND name=? AND deleted=0",
                        type_id, name)

    def choices(self, field_row):
        """Варианты выпадающего списка для графы (или None, если графа не списочная)."""
        dt = field_row["data_type"]
        if dt == "марка":
            return self.ref_names("марка")
        if dt == "ответственный":
            return self.ref_names("ответственный")
        if dt == "руководитель":     # руководитель смены - свой справочник; пока пуст -
            return self.ref_names("руководитель") or self.ref_names("ответственный")
        if dt == "список" and field_row["choices"]:
            return [c.strip() for c in field_row["choices"].split(";") if c.strip()]
        return None

    def fix_negative_masses(self):
        """Отрицательная масса в книге = «нет данных» (вычитание из пустой ячейки) -> 0.
        Правка помечается временем, поэтому уходит и в другие копии при синхронизации."""
        rows = self.q("SELECT v.item_id, v.field_id FROM item_value v JOIN type_field f"
                      " ON f.id=v.field_id WHERE f.name LIKE '%асс%'"
                      " AND v.value<>'' AND CAST(v.value AS REAL) < 0")
        for r in rows:
            self._update("item_value", "item_id=? AND field_id=?",
                         (r["item_id"], r["field_id"]), value="0")
        return len(rows)

    # ------------------------------------------------------------ миграция
    def _migrate(self):
        """Старая база без uid/updated_at: добавляем колонки и раздаём коды."""
        icols = {r[1] for r in self.con.execute("PRAGMA table_info(item)")}
        for col in ("tp_start", "cure_start", "cure_end"):      # моменты этапов (v3)
            if col not in icols:
                self.con.execute(f"ALTER TABLE item ADD COLUMN {col} TEXT DEFAULT ''")
        rcols = {r[1] for r in self.con.execute("PRAGMA table_info(ref)")}
        if "num" not in rcols:                                  # минимум отверждения марки
            self.con.execute("ALTER TABLE ref ADD COLUMN num REAL")
        tcols = {r[1] for r in self.con.execute("PRAGMA table_info(item_type)")}
        for col in ("split_into", "part_labels"):       # деление - свойство шаблона типа
            if col not in tcols:
                self.con.execute(f"ALTER TABLE item_type ADD COLUMN {col} TEXT DEFAULT ''")
        fcols = {r[1] for r in self.con.execute("PRAGMA table_info(type_field)")}
        if "grp" not in fcols:
            self.con.execute("ALTER TABLE type_field ADD COLUMN grp TEXT DEFAULT ''")
        bcols = {r[1] for r in self.con.execute("PRAGMA table_info(batch)")}
        if "cure_hours" not in bcols:
            self.con.execute("ALTER TABLE batch ADD COLUMN cure_hours REAL")
        for table in SYNC_TABLES:
            cols = {r[1] for r in self.con.execute(f"PRAGMA table_info({table})")}
            for col, decl in (("uid", "TEXT"), ("updated_at", "TEXT DEFAULT ''"),
                              ("updated_by", "TEXT DEFAULT ''"),
                              ("deleted", "INTEGER DEFAULT 0")):
                if col not in cols:
                    self.con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
            key = "rowid"
            for row in self.con.execute(f"SELECT {key} FROM {table} WHERE uid IS NULL "
                                        "OR uid=''").fetchall():
                self.con.execute(f"UPDATE {table} SET uid=?, updated_at=? WHERE {key}=?",
                                 (new_uid(), "1970-01-01T00:00:00.000+00:00", row[0]))
        for table in SYNC_TABLES:
            self.con.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS ux_{table}_uid ON {table}(uid)")
        self.con.commit()

    # ------------------------------------------------------------ служебное
    def q(self, sql, *args):
        return self.con.execute(sql, args).fetchall()

    def one(self, sql, *args):
        return self.con.execute(sql, args).fetchone()

    def _stamp(self):
        return {"updated_at": now_utc(), "updated_by": self.me}

    def _insert(self, table, **cols):
        cols.setdefault("uid", new_uid())
        cols.update(self._stamp())
        names = ",".join(cols)
        marks = ",".join("?" * len(cols))
        cur = self.con.execute(f"INSERT INTO {table}({names}) VALUES({marks})",
                               tuple(cols.values()))
        return cur.lastrowid

    def _update(self, table, where, args, **cols):
        cols.update(self._stamp())
        sets = ",".join(f"{k}=?" for k in cols)
        self.con.execute(f"UPDATE {table} SET {sets} WHERE {where}",
                         (*cols.values(), *args))

    def log(self, action, target, field="", old="", new=""):
        self._insert("audit_log", ts=datetime.now().isoformat(timespec="seconds"),
                     action=action, target=target, field=field,
                     old=str(old), new=str(new))

    def get_setting(self, key, default=None):
        row = self.one("SELECT value FROM settings WHERE key=?", key)
        return row["value"] if row else default

    def set_setting(self, key, value):
        self.con.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, value))
        if key in SHARED_SETTINGS:
            self.con.execute("INSERT OR REPLACE INTO settings VALUES(?,?)",
                             (key + "@ts", now_utc()))
        self.con.commit()

    def check_password(self, password: str) -> bool:
        return _hash(password) == self.get_setting("password")

    def change_password(self, new: str):
        self.set_setting("password", _hash(new))
        self.log("смена пароля", "")
        self.con.commit()

    # --------------------------------------------------------------- статусы
    def statuses(self):
        return self.q("SELECT * FROM status WHERE deleted=0 ORDER BY ord")

    def status_color(self, name):
        row = self.one("SELECT color FROM status WHERE name=?", name)
        return row["color"] if row else "#FFFFFF"

    # ------------------------------------------------------------------ типы
    def types(self):
        return self.q("SELECT * FROM item_type WHERE deleted=0 ORDER BY id")

    def type_row(self, type_id):
        return self.one("SELECT * FROM item_type WHERE id=?", type_id)

    def type_by_name(self, name):
        return self.one("SELECT * FROM item_type WHERE name=? AND deleted=0", name)

    def fields(self, type_id):
        return self.q("SELECT * FROM type_field WHERE type_id=? AND deleted=0 ORDER BY ord",
                      type_id)

    def save_type(self, name, prefix, tp_hours, cure_min, cure_max, fields,
                  nominal_mass=None, type_id=None, split_into="", part_labels=""):
        """fields: [{name, data_type, unit, choices, calc, on_tile}] в нужном порядке.
        split_into - типы, на которые делится изделие (через запятую, можно сам тип);
        part_labels - названия частей, когда изделие этого типа получено делением."""
        if part_labels and not any(f["name"] == "Позиция" for f in fields):
            fields = [{"name": "Позиция", "data_type": "список", "choices": part_labels,
                       "grp": "до"}] + list(fields)
        if type_id is None:
            type_id = self._insert("item_type", name=name, prefix=prefix, tp_hours=tp_hours,
                                   cure_min=cure_min, cure_max=cure_max,
                                   nominal_mass=nominal_mass, split_into=split_into,
                                   part_labels=part_labels)
            self.log("новый тип", name)
        else:
            self._update("item_type", "id=?", (type_id,), name=name, prefix=prefix,
                         tp_hours=tp_hours, cure_min=cure_min, cure_max=cure_max,
                         nominal_mass=nominal_mass, split_into=split_into,
                         part_labels=part_labels)
            self.log("правка типа", name)
        existing = {f["name"]: f["id"] for f in self.fields(type_id)}
        keep = set()
        for order, f in enumerate(fields):
            cols = dict(grp=f.get("grp") or guess_group(f["name"]),
                        data_type=f.get("data_type", "текст"), unit=f.get("unit", ""),
                        choices=f.get("choices", ""), calc=f.get("calc", ""),
                        on_tile=int(f.get("on_tile", 0)), ord=order)
            if f["name"] in existing:
                fid = existing[f["name"]]
                self._update("type_field", "id=?", (fid,), **cols)
            else:
                fid = self._insert("type_field", type_id=type_id, name=f["name"], **cols)
            keep.add(fid)
        for fid in set(existing.values()) - keep:
            self._update("type_field", "id=?", (fid,), deleted=1)
        self.con.commit()
        return type_id

    # --------------------------------------------------------------- партии
    def batches(self, type_id=None):
        if type_id is None:
            return self.q("SELECT * FROM batch WHERE deleted=0 ORDER BY id")
        return self.q("SELECT * FROM batch WHERE type_id=? AND deleted=0 ORDER BY id", type_id)

    def batch(self, batch_id):
        return self.one("SELECT * FROM batch WHERE id=?", batch_id)

    def batch_by_number(self, number):
        return self.one("SELECT * FROM batch WHERE number=? AND deleted=0", number)

    def insert_batch(self, type_id, number, tp_start, recipe="", notes="", cure_hours=None):
        batch_id = self._insert("batch", type_id=type_id, number=number, tp_start=tp_start,
                                recipe=recipe, notes=notes, cure_hours=cure_hours)
        self.log("новая партия", number)
        return batch_id

    def create_batch(self, type_id, number, tp_start, recipe="", notes="",
                     n_items=1, values=None, cure_hours=None, status="План"):
        """Партия + её изделия number.01 ... number.NN (новые - в «Плане»)."""
        batch_id = self.insert_batch(type_id, number, tp_start, recipe, notes, cure_hours)
        ids = [self.add_item(batch_id, values=values, commit=False, status=status)
               for _ in range(n_items)]
        self.con.commit()
        return batch_id, ids

    def update_batch(self, batch_id, **kw):
        old = self.batch(batch_id)
        self._update("batch", "id=?", (batch_id,), **kw)
        for key, value in kw.items():
            self.log("правка партии", old["number"], key, old[key], value)
        self.con.commit()

    def move_batch(self, batch_id, new_number, new_tp_start, new_pour_date=""):
        """
        Перенос (запланированной) партии на другую дату. Номер партии содержит дату,
        поэтому меняются и номера изделий. Если на новую дату партия уже есть -
        изделия переходят в неё со следующими свободными номерами.
        """
        src = self.batch(batch_id)
        target = self.batch_by_number(new_number)
        items = self.items(batch_id=batch_id)
        if target and target["id"] != batch_id:
            for it in items:
                taken = {r["number"] for r in self.q("SELECT number FROM item WHERE batch_id=?",
                                                     target["id"])}
                n = 1
                while f"{new_number}.{n:02d}" in taken:
                    n += 1
                self._update("item", "id=?", (it["id"],), batch_id=target["id"],
                             number=f"{new_number}.{n:02d}")
            self._update("batch", "id=?", (batch_id,), deleted=1)
            dest_id = target["id"]
        else:
            self._update("batch", "id=?", (batch_id,), number=new_number, tp_start=new_tp_start)
            for it in items:
                suffix = it["number"].split(".")[-1] if "." in it["number"] else "01"
                self._update("item", "id=?", (it["id"],), number=f"{new_number}.{suffix}")
            dest_id = batch_id
        if new_pour_date:
            for it in self.items(batch_id=dest_id):
                self.set_value(it["id"], "Дата заливки", new_pour_date, commit=False, log=False)
        self.log("перенос партии", src["number"], "tp_start", src["tp_start"], new_tp_start)
        self.con.commit()
        return dest_id

    def rename_batch(self, batch_id, new_number):
        """Новый номер партии (по паролю). Номера изделий меняют только начало:
        ПДЛНК13102026.01.В -> <новый>.01.В. Если такой номер уже занят - ValueError."""
        new_number = new_number.strip()
        src = self.batch(batch_id)
        if not new_number or new_number == src["number"]:
            return False
        if self.batch_by_number(new_number):
            raise ValueError(f"Партия {new_number} уже есть")
        old = src["number"]
        items = self.items(batch_id=batch_id)
        for it in items:
            tail = it["number"][len(old):] if it["number"].startswith(old) else "." + it["number"]
            if self.item_by_number(new_number + tail):
                raise ValueError(f"Изделие {new_number + tail} уже есть")
        self._update("batch", "id=?", (batch_id,), number=new_number)
        for it in items:
            tail = it["number"][len(old):] if it["number"].startswith(old) else "." + it["number"]
            self._update("item", "id=?", (it["id"],), number=new_number + tail)
        self.log("переименование партии", old, "number", old, new_number)
        self.con.commit()
        return True

    def rename_item(self, item_id, new_number):
        """Новый номер одного изделия (по паролю); занятый номер - ValueError."""
        new_number = new_number.strip()
        it = self.item(item_id)
        if not new_number or new_number == it["number"]:
            return False
        if self.item_by_number(new_number):
            raise ValueError(f"Изделие {new_number} уже есть")
        self._update("item", "id=?", (item_id,), number=new_number)
        self.log("переименование изделия", it["number"], "number", it["number"], new_number)
        self.con.commit()
        return True

    # -------------------------------------------------------------- изделия
    def items(self, type_id=None, batch_id=None):
        sql, args = "SELECT * FROM item WHERE deleted=0", []
        if type_id is not None:
            sql += " AND type_id=?"; args.append(type_id)
        if batch_id is not None:
            sql += " AND batch_id=?"; args.append(batch_id)
        return self.q(sql + " ORDER BY number", *args)

    def item(self, item_id):
        return self.one("SELECT * FROM item WHERE id=?", item_id)

    def item_by_number(self, number):
        return self.one("SELECT * FROM item WHERE number=? AND deleted=0", number)

    def children(self, item_id):
        return self.q("SELECT * FROM item WHERE parent_id=? AND deleted=0 ORDER BY number",
                      item_id)

    def add_item(self, batch_id, number=None, status="В наличии", parent_id=None,
                 values=None, commit=True):
        batch = self.batch(batch_id)
        if number is None:
            # следующий свободный номер (учитываем и удалённые - номер не переиспользуем)
            taken = {r["number"] for r in self.q("SELECT number FROM item WHERE batch_id=?",
                                                 batch_id)}
            n = 1
            while f"{batch['number']}.{n:02d}" in taken:
                n += 1
            number = f"{batch['number']}.{n:02d}"
        item_id = self._insert("item", batch_id=batch_id, type_id=batch["type_id"],
                               number=number, status=status, parent_id=parent_id,
                               created=datetime.now().isoformat(timespec="seconds"))
        values = dict(values or {})
        values.setdefault("Температура", DEFAULT_TEMPERATURE)
        if batch["recipe"]:
            values.setdefault("Марка", batch["recipe"])
        for field_name, value in values.items():
            self.set_value(item_id, field_name, value, commit=False, log=False)
        self.log("новое изделие", number)
        if commit:
            self.con.commit()
        return item_id

    def delete_item(self, item_id):
        it = self.item(item_id)
        for child in self.children(item_id):
            self._update("item", "id=?", (child["id"],), parent_id=None)
        self._update("item", "id=?", (item_id,), deleted=1)
        self.log("удаление изделия", it["number"])
        if not self.items(batch_id=it["batch_id"]):          # пустая партия
            self._update("batch", "id=?", (it["batch_id"],), deleted=1)
        self.con.commit()

    def set_status(self, item_id, status):
        it = self.item(item_id)
        self._update("item", "id=?", (item_id,), status=status)
        self.log("статус", it["number"], "status", it["status"], status)
        self.con.commit()

    def set_stage_times(self, item_id, **times):
        """tp_start / cure_start / cure_end - моменты этапов, фиксирует программа."""
        self._update("item", "id=?", (item_id,), **times)
        self.con.commit()

    def set_in_work(self, item_id, flag: bool):
        self._update("item", "id=?", (item_id,), in_work=int(flag))
        self.con.commit()

    def set_parent(self, item_id, parent_id):
        self._update("item", "id=?", (item_id,), parent_id=parent_id)

    def values(self, item_id) -> dict:
        """{имя колонки: значение} для изделия."""
        rows = self.q("SELECT f.name, v.value FROM item_value v JOIN type_field f"
                      " ON f.id=v.field_id WHERE v.item_id=? AND v.deleted=0"
                      " AND f.deleted=0", item_id)
        return {r["name"]: r["value"] for r in rows}

    def set_value(self, item_id, field_name, value, commit=True, log=True):
        it = self.item(item_id)
        field = self.one("SELECT id FROM type_field WHERE type_id=? AND name=? AND deleted=0",
                         it["type_id"], field_name)
        if field is None:
            return
        old = self.one("SELECT value FROM item_value WHERE item_id=? AND field_id=?",
                       item_id, field["id"])
        value = "" if value is None else str(value)
        if old is None:
            self._insert("item_value", item_id=item_id, field_id=field["id"], value=value)
        elif old["value"] != value:
            self._update("item_value", "item_id=? AND field_id=?", (item_id, field["id"]),
                         value=value)
        else:
            return
        if log:
            self.log("значение", it["number"], field_name, old["value"] if old else "", value)
        if commit:
            self.con.commit()

    # ---------------------------------------------------------------- деление
    def split_item(self, item_id, child_type_id, child_batch_number=None, n_children=2,
                   inherit=("Дата заливки", "Марка"), split_date=None):
        """
        Деление изделия. Родитель -> «Разделено», потомки ссылаются на него.
          * другой тип (Подельник -> Лунь): потомки - партия child_batch_number
            (номер по дате деления), напр. ЛН28102026.01, .02;
          * тот же тип (залили Лунь-заготовку и распилили): потомки остаются в партии
            родителя с номерами <родитель>.В / .Н (или .1, .2 ... если частей больше 2).
        Дата заливки и марка дублируются от предка; масса у каждой части своя.
        Если у типа частей заданы «Части при делении» (напр. Верх;Низ) - части получают
        их по порядку в графу «Позиция», а при распиле - и в номер (.В, .Н).
        """
        parent = self.item(item_id)
        parent_batch = self.batch(parent["batch_id"])
        values = {k: v for k, v in self.values(item_id).items() if k in inherit and v}
        if not values.get("Дата заливки") and parent["parent_id"]:      # цепочка делений
            pv = self.values(parent["parent_id"]).get("Дата заливки")
            if pv:
                values["Дата заливки"] = pv
        same_type = child_type_id == parent["type_id"]
        labels = self.part_labels(child_type_id)
        has_pos = bool(labels) and bool(self.field(child_type_id, "Позиция"))
        if same_type:
            child_batch_id = parent["batch_id"]
            initials = [lb[0].upper() for lb in labels]
            if labels and n_children <= len(labels) and len(set(initials[:n_children])) == n_children:
                suffixes = initials[:n_children]
            else:
                suffixes = [str(k + 1) for k in range(n_children)]
            numbers = [f"{parent['number']}.{s}" for s in suffixes]
            target = parent_batch["number"]
        else:
            existing = self.batch_by_number(child_batch_number)
            if existing:
                child_batch_id = existing["id"]
            else:
                child_batch_id = self.insert_batch(child_type_id, child_batch_number,
                                                   parent_batch["tp_start"],
                                                   parent_batch["recipe"], f"Из {parent['number']}")
            numbers = [None] * n_children
            target = child_batch_number
        ids = [self.add_item(child_batch_id, number=num, parent_id=item_id, values=values,
                             commit=False) for num in numbers]
        if has_pos:                                         # напр. Лунь: верх и низ
            for k, cid in enumerate(ids):
                self.set_value(cid, "Позиция", labels[k % len(labels)], commit=False, log=False)
        self._update("item", "id=?", (item_id,), status="Разделено")
        self.log("деление", parent["number"], "", "",
                 f"{n_children} шт. -> {target} ({split_date or ''})")
        self.con.commit()
        return ids

    def lineage(self, item_id):
        """Цепочка предков (от корня) и дерево потомков."""
        chain, cur = [], self.item(item_id)
        while cur and cur["parent_id"]:
            cur = self.item(cur["parent_id"])
            chain.insert(0, cur)

        def tree(iid):
            return [(c, tree(c["id"])) for c in self.children(iid)]
        return chain, tree(item_id)

    def history(self, number):
        return self.q("SELECT * FROM audit_log WHERE target=? ORDER BY ts DESC, id DESC",
                      number)

    def close(self):
        self.con.close()
