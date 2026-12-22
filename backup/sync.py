# -*- coding: utf-8 -*-
"""
Синхронизация локальной базы с копией на Google Диске.

Работа всегда идёт с локальным файлом (физический диск). При синхронизации:
    1. берётся блокировка registry.lock в папке Диска (защита от двух
       одновременных сохранений);
    2. копия с Диска читается во временный файл (SQLite backup API -
       не простое копирование, недописанный файл не попадёт в работу);
    3. слияние построчно: новые записи с обеих сторон объединяются,
       одна и та же запись/ячейка - побеждает более позднее изменение,
       если её меняли обе стороны после прошлой синхронизации - это конфликт,
       проигравшее значение пишется в журнал и в отчёт;
    4. объединённая база записывается на Диск (через временный файл
       и замену), раз в сутки там же сохраняется резервная копия.

Удаления едут как отметка deleted=1, поэтому удалённое не воскресает.
"""

import os
import shutil
import sqlite3
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from db import Database, SHARED_SETTINGS, now_utc, who

REMOTE_NAME = "registry.sqlite"
LOCK_NAME = "registry.lock"
LOCK_STALE_S = 120          # чужая блокировка старше - считается брошенной
LOCK_WAIT_S = 20

# внешние ключи: колонка -> таблица, на которую ссылается
FK = {
    "type_field": {"type_id": "item_type"},
    "batch": {"type_id": "item_type"},
    "item": {"batch_id": "batch", "type_id": "item_type", "parent_id": "item"},
    "item_value": {"item_id": "item", "field_id": "type_field"},
}
# естественные ключи: одна и та же сущность, заведённая в двух копиях независимо
# (например, обе копии загружены из одной книги Excel) - сводится в одну запись
NATURAL = {"ref": ("kind", "name"), "item_type": ("name",), "type_field": ("type_id", "name"),
           "batch": ("number",), "item": ("number",)}
ORDER = ["status", "ref", "item_type", "type_field", "batch", "item", "item_value", "audit_log"]
STAMP = ("uid", "updated_at", "updated_by")
META = ("created",)            # служебные поля - не повод для обновления/конфликта


@dataclass
class Conflict:
    what: str
    local: str
    remote: str
    winner: str             # "здесь" / "Диск"
    remote_by: str


@dataclass
class SyncReport:
    ok: bool = True
    message: str = ""
    pulled: dict = field(default_factory=dict)       # таблица -> новых/обновлённых
    conflicts: list = field(default_factory=list)
    duplicates: list = field(default_factory=list)

    def summary(self) -> str:
        if not self.ok:
            return self.message
        parts = [self.message] if self.message else []
        got = {k: v for k, v in self.pulled.items() if v and k != "audit_log"}
        if got:
            names = {"item": "изделий", "item_value": "значений", "batch": "партий",
                     "item_type": "типов", "type_field": "колонок", "status": "статусов"}
            parts.append("С Диска получено: " +
                         ", ".join(f"{names.get(k, k)} {v}" for k, v in got.items()))
        else:
            parts.append("Новых изменений с Диска нет")
        if self.conflicts:
            parts.append(f"Конфликтов: {len(self.conflicts)} (оставлено более позднее)")
            parts += [f"  • {c.what}: здесь «{c.local}», на Диске «{c.remote}» "
                      f"({c.remote_by}) -> {c.winner}" for c in self.conflicts[:15]]
        if self.duplicates:
            parts.append(f"Партии, заведённые в обеих копиях, объединены по номеру "
                         f"({len(self.duplicates)}): " + ", ".join(self.duplicates[:10])
                         + (" …" if len(self.duplicates) > 10 else ""))
        return "\n".join(parts)


# ----------------------------------------------------------------- блокировка
class DriveLock:

    def __init__(self, folder: Path):
        self.path = folder / LOCK_NAME
        self.me = who()

    def __enter__(self):
        deadline = time.time() + LOCK_WAIT_S
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, f"{self.me}\n{datetime.now().isoformat()}".encode())
                os.close(fd)
                return self
            except FileExistsError:
                try:
                    age = time.time() - self.path.stat().st_mtime
                    owner = self.path.read_text(encoding="utf-8").split("\n")[0]
                except OSError:
                    continue
                if age > LOCK_STALE_S or owner == self.me:
                    self.path.unlink(missing_ok=True)
                    continue
                if time.time() > deadline:
                    raise TimeoutError(f"База на Диске занята: сохраняет {owner}")
                time.sleep(1)

    def __exit__(self, *exc):
        try:
            self.path.unlink(missing_ok=True)
        except OSError:
            pass


# --------------------------------------------------------------- копирование
def _backup_file(src: str, dst: str):
    """Согласованная копия SQLite (не простое копирование файла)."""
    source = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    target = sqlite3.connect(dst)
    with target:
        source.backup(target)
    target.close()
    source.close()


def _push(db: Database, folder: Path):
    tmp = folder / (REMOTE_NAME + ".tmp")
    db.con.commit()
    target = sqlite3.connect(tmp)
    with target:
        db.con.backup(target)
    target.close()
    os.replace(tmp, folder / REMOTE_NAME)


def _daily_backup(folder: Path):
    remote = folder / REMOTE_NAME
    if not remote.exists():
        return
    bdir = folder / "backup"
    bdir.mkdir(exist_ok=True)
    dst = bdir / f"registry_{datetime.now():%Y%m%d}.sqlite"
    if not dst.exists():
        shutil.copy2(remote, dst)
        olds = sorted(bdir.glob("registry_*.sqlite"))
        for old in olds[:-30]:                      # храним 30 последних дней
            old.unlink(missing_ok=True)


# -------------------------------------------------------------------- слияние
class Merger:

    def __init__(self, local: Database, remote: Database, last_sync: str):
        self.L, self.R, self.last = local, remote, last_sync or ""
        self.report = SyncReport()
        self.uid_to_local = {}       # (таблица, uid) -> локальный id
        self.remote_uid = {}         # (таблица, удалённый id) -> uid
        self.pending_parent = []     # (локальный id изделия, uid родителя)

    # --- сопоставление id <-> uid
    def _local_id(self, table, uid):
        key = (table, uid)
        if key not in self.uid_to_local:
            row = self.L.one(f"SELECT rowid AS id FROM {table} WHERE uid=?", uid)
            if row is None:
                return None                      # не кэшируем: запись может появиться позже
            self.uid_to_local[key] = row["id"]
        return self.uid_to_local[key]

    def _r_uid(self, table, rid):
        if rid is None:
            return None
        key = (table, rid)
        if key not in self.remote_uid:
            row = self.R.one(f"SELECT uid FROM {table} WHERE rowid=?", rid)
            self.remote_uid[key] = row["uid"] if row else None
        return self.remote_uid[key]

    def _cols(self, table):
        return [r[1] for r in self.L.con.execute(f"PRAGMA table_info({table})")]

    def _mapped(self, table, rrow):
        """Строка с Диска -> значения колонок в локальных id."""
        out = {}
        for col in self._cols(table):
            if col == "id":
                continue
            value = rrow[col] if col in rrow.keys() else None
            ref = FK.get(table, {}).get(col)
            if ref and value is not None:
                ruid = self._r_uid(ref, value)
                value = self._local_id(ref, ruid) if ruid else None
                if table == "item" and col == "parent_id" and value is None and ruid:
                    out["_parent_uid"] = ruid          # родитель ещё не доехал
            out[col] = value
        return out

    def _find_local(self, table, rrow, values=None):
        if table == "status":
            return self.L.one("SELECT rowid AS _rid, * FROM status WHERE name=?", rrow["name"])
        if table == "item_value":
            item = self._local_id("item", self._r_uid("item", rrow["item_id"]))
            fld = self._local_id("type_field", self._r_uid("type_field", rrow["field_id"]))
            if item is None or fld is None:
                return None
            return self.L.one("SELECT rowid AS _rid, * FROM item_value WHERE item_id=? AND field_id=?",
                              item, fld)
        row = self.L.one(f"SELECT rowid AS _rid, * FROM {table} WHERE uid=?", rrow["uid"])
        if row is not None or table not in NATURAL or values is None:
            return row
        keys = NATURAL[table]
        if any(values.get(k) is None for k in keys):
            return None
        where = " AND ".join(f"{k}=?" for k in keys)
        for cand in self.L.q(f"SELECT rowid AS _rid, * FROM {table} WHERE {where} AND deleted=0",
                             *[values[k] for k in keys]):
            # кандидат - та же сущность, только если его кода нет на Диске
            if self.R.one(f"SELECT 1 FROM {table} WHERE uid=?", cand["uid"]) is None:
                self.L.con.execute(f"UPDATE {table} SET uid=? WHERE rowid=?",
                                   (rrow["uid"], cand["_rid"]))
                self.uid_to_local[(table, rrow["uid"])] = cand["_rid"]
                if table == "batch" and not rrow["deleted"]:
                    self.report.duplicates.append(rrow["number"])
                return self.L.one(f"SELECT rowid AS _rid, * FROM {table} WHERE rowid=?",
                                  cand["_rid"])
        return None

    def _describe(self, table, lrow):
        try:
            if table == "item_value":
                it = self.L.item(lrow["item_id"])
                f = self.L.one("SELECT name FROM type_field WHERE id=?", lrow["field_id"])
                return f"{it['number']} / {f['name']}"
            if table == "item":
                return lrow["number"]
            if table == "batch":
                return f"партия {lrow['number']}"
            if table == "item_type":
                return f"тип {lrow['name']}"
            if table == "type_field":
                return f"колонка {lrow['name']}"
            return f"{table} {lrow['name'] if 'name' in lrow.keys() else ''}"
        except Exception:
            return table

    @staticmethod
    def _show(table, row):
        if row["deleted"]:
            return "удалено"
        if table == "item_value":
            return row["value"]
        if table == "item":
            return row["status"]
        return "изменено"

    # --- запись
    def _write(self, table, values, local_row=None):
        values = {k: v for k, v in values.items() if not k.startswith("_")}
        if local_row is None:
            cols = ",".join(values)
            cur = self.L.con.execute(
                f"INSERT INTO {table}({cols}) VALUES({','.join('?' * len(values))})",
                tuple(values.values()))
            new_id = cur.lastrowid
            if "uid" in values:
                self.uid_to_local[(table, values["uid"])] = new_id
            return new_id
        values.pop("uid", None) if table in ("item_value", "status") else None
        sets = ",".join(f"{k}=?" for k in values)
        self.L.con.execute(f"UPDATE {table} SET {sets} WHERE rowid=?",
                           (*values.values(), local_row["_rid"]))
        return local_row["_rid"]

    def merge_table(self, table):
        n = 0
        data_cols = [c for c in self._cols(table) if c not in ("id",) + STAMP + META]
        for r in self.R.q(f"SELECT rowid, * FROM {table}"):
            values = self._mapped(table, r)
            if table == "item_value" and (values["item_id"] is None or values["field_id"] is None):
                continue                               # изделие/колонка не доехали
            local = self._find_local(table, r, values)
            if local is None:
                new_id = self._write(table, values)
                n += 1
                if "_parent_uid" in values:
                    self.pending_parent.append((new_id, values["_parent_uid"]))
                continue
            if table == "audit_log":
                continue                               # журнал только дополняется
            same = all(str(local[c]) == str(values.get(c)) for c in data_cols)
            if same:
                continue
            l_new, r_new = local["updated_at"] or "", r["updated_at"] or ""
            # без прошлой синхронизации нет точки отсчёта - конфликтом не считаем
            both = bool(self.last) and l_new > self.last and r_new > self.last
            if r_new > l_new:
                if both:
                    self._conflict(table, local, r, winner="Диск")
                self._write(table, values, local)
                if "_parent_uid" in values:
                    self.pending_parent.append((local["_rid"], values["_parent_uid"]))
                n += 1
            elif both:
                self._conflict(table, local, r, winner="здесь")
        self.report.pulled[table] = n

    def _conflict(self, table, local, remote, winner):
        c = Conflict(self._describe(table, local), self._show(table, local),
                     self._show(table, remote), winner, remote["updated_by"])
        self.report.conflicts.append(c)
        self.L.log("конфликт синхронизации", c.what.split(" / ")[0],
                   c.what.split(" / ")[-1], f"здесь: {c.local}",
                   f"Диск: {c.remote} ({c.remote_by}); оставлено: {c.winner}")

    def merge_settings(self):
        for key in SHARED_SETTINGS:
            rv, rts = self.R.get_setting(key), self.R.get_setting(key + "@ts") or ""
            lts = self.L.get_setting(key + "@ts") or ""
            if rv is not None and rts > lts:
                self.L.con.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, rv))
                self.L.con.execute("INSERT OR REPLACE INTO settings VALUES(?,?)",
                                   (key + "@ts", rts))

    def run(self) -> SyncReport:
        for table in ORDER:
            self.merge_table(table)
        for item_id, parent_uid in self.pending_parent:
            pid = self._local_id("item", parent_uid)
            if pid:
                self.L.con.execute("UPDATE item SET parent_id=? WHERE id=?", (pid, item_id))
        self.merge_settings()
        self.L.con.commit()
        return self.report


# --------------------------------------------------------------- точка входа
def synchronize(db: Database, drive_folder: str) -> SyncReport:
    """Слить локальную базу с копией в папке Google Диска и выложить результат."""
    folder = Path(drive_folder)
    if not folder.is_dir():
        return SyncReport(False, f"Папка Диска недоступна: {folder}")
    remote = folder / REMOTE_NAME
    try:
        with DriveLock(folder):
            if not remote.exists():
                _push(db, folder)
                report = SyncReport(message="На Диске создана первая копия базы")
            else:
                _daily_backup(folder)
                with tempfile.TemporaryDirectory() as tmpdir:
                    tmp = os.path.join(tmpdir, "remote.sqlite")
                    _backup_file(str(remote), tmp)
                    rdb = Database(tmp, backup=False)
                    try:
                        report = Merger(db, rdb, db.get_setting("last_sync")).run()
                    finally:
                        rdb.close()
                _push(db, folder)
            stamp = now_utc()
            db.set_setting("last_sync", stamp)
            report.message = report.message or f"Синхронизировано {datetime.now():%d.%m.%Y %H:%M}"
            return report
    except TimeoutError as e:
        return SyncReport(False, str(e))
    except (OSError, sqlite3.DatabaseError) as e:
        db.con.rollback()
        return SyncReport(False, f"Ошибка синхронизации: {e}")
