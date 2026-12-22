# -*- coding: utf-8 -*-
"""Виджеты Qt-версии: скругление таблиц, календарь, поток плиток."""

from datetime import datetime

from PySide6.QtCore import Qt, QRectF, QPoint, Signal, QEvent, QTime, QDate, QObject
from PySide6.QtGui import (QColor, QFont, QPainter, QPainterPath, QPen, QFontMetrics,
                           QTextCharFormat)
from PySide6.QtWidgets import (QWidget, QFrame, QVBoxLayout, QHBoxLayout, QCalendarWidget,
                               QTimeEdit, QPushButton, QLabel, QAbstractScrollArea, QComboBox,
                               QStyledItemDelegate, QGraphicsDropShadowEffect)

import tp_calc
from common import PANEL, PANEL2, TEXT, ACCENT, RADIUS
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QAbstractItemView


# --------------------------------------------- скруглённые выпадающие списки
class _PillDelegate(QStyledItemDelegate):
    """Пункт списка: высота не меньше строки текста + поля (иначе строки слипались)."""

    def sizeHint(self, opt, idx):
        s = super().sizeHint(opt, idx)
        s.setHeight(max(s.height(), QFontMetrics(opt.font).height() + 12))
        return s


class RoundPopups(QObject):
    """
    Фильтр на всё приложение: у каждого QComboBox окно списка делается без рамки
    и с прозрачным фоном - тогда скругление из стиля (border-radius) видно,
    а не обрезается квадратным окном. Пункты рисует обычный делегат - работают
    скруглённые «таблетки» наведения из стиля.
    """

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Polish and isinstance(obj, QComboBox) and \
                not obj.property("_round"):
            obj.setProperty("_round", True)
            obj.setItemDelegate(_PillDelegate(obj))
            popup = obj.view().window()
            popup.installEventFilter(self)
            popup.setProperty("_combo", obj)
            popup.setWindowFlags(Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
            popup.setAttribute(Qt.WA_TranslucentBackground)
            popup.setStyleSheet("QComboBoxPrivateContainer { background: transparent; border: none; }")
            obj.view().setVerticalScrollMode(obj.view().ScrollMode.ScrollPerPixel)
        elif ev.type() == QEvent.Show and obj.property("_combo") is not None:
            # ширина списка - по самому длинному пункту (не обрезать «ЛИ — успешно»)
            combo = obj.property("_combo")
            fm = QFontMetrics(combo.view().font())
            need = max([fm.horizontalAdvance(combo.itemText(i)) for i in range(combo.count())] or [0])
            need += 60
            if obj.width() < need:
                obj.resize(need, obj.height())
        return False


# ------------------------------------------------------------- скругление таблиц
class RoundCorners(QWidget):
    """
    Прозрачный слой поверх таблицы: закрашивает цветом панели всё, что за пределами
    скруглённого прямоугольника «заголовок + строки». Сглаженные углы сверху -
    по заголовку, снизу - по последней строке (или по низу таблицы, если строки
    не помещаются). Мышь проходит насквозь.
    """

    def __init__(self, view, bg=PANEL, radius=RADIUS):
        super().__init__(view)
        self.view, self.bg, self.r = view, QColor(bg), radius
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        view.installEventFilter(self)
        if isinstance(view, QAbstractScrollArea):
            view.verticalScrollBar().valueChanged.connect(self.update)
            view.horizontalScrollBar().valueChanged.connect(self.update)
        self.setGeometry(view.rect())
        self.raise_()

    def eventFilter(self, obj, ev):
        if obj is self.view and ev.type() in (QEvent.Resize, QEvent.Show, QEvent.LayoutRequest):
            self.setGeometry(self.view.rect())
            self.raise_()
        return False

    def content_bottom(self):
        v = self.view
        try:
            rows = v.model().rowCount()
            top = v.viewport().y()                      # = высота заголовка
            if rows == 0:
                return top + self.r
            last = v.rowViewportPosition(rows - 1) + v.rowHeight(rows - 1)
            return min(v.viewport().geometry().bottom() + 1, top + last)
        except Exception:
            return self.height()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        bottom = max(self.r * 2, self.content_bottom())
        outer = QPainterPath()
        outer.addRect(QRectF(self.rect()))
        inner = QPainterPath()
        # полпикселя внутрь: иначе по краю скругления оставалась светлая линия
        inner.addRoundedRect(QRectF(0.5, 0.5, w - 1, bottom - 1), self.r, self.r)
        # закрашиваем только углы (не всю область под строками - там фон таблицы)
        corners = QPainterPath()
        k = self.r + 1
        for x, y in ((0, 0), (w - k, 0), (0, bottom - k), (w - k, bottom - k)):
            corners.addRect(QRectF(x, y, k, k))
        p.fillPath(corners.intersected(outer.subtracted(inner)), self.bg)
        # всё ниже последней строки - фоном панели (при дробном масштабе Windows
        # строка «вылезала» на пиксель и под скруглением была светлая линия)
        if bottom < self.height():
            p.fillRect(QRectF(0, bottom - 0.5, w, self.height() - bottom + 1), self.bg)
        p.end()


# ----------------------------------------------------- список для ячейки
class ListPopup(QFrame):
    """
    Выпадающий список прямо под ячейкой таблицы - такой же, как у полей выбора
    (скруглённая тёмная панель, пункты-«таблетки»). Сама ячейка при этом не
    меняется: ни поля поверх неё, ни сдвига текста.
    """

    def __init__(self, parent, cell_rect_global, values, current, on_pick):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.on_pick = on_pick
        self.setAttribute(Qt.WA_TranslucentBackground)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.lst = QListWidget()
        self.lst.setItemDelegate(_PillDelegate(self.lst))
        self.lst.setStyleSheet(
            f"QListWidget {{ background: {PANEL2}; color: {TEXT}; border: 1px solid #555;"
            f" border-radius: 10px; padding: 4px; outline: 0; }}"
            "QListWidget::item { padding: 2px 10px; border-radius: 6px; }"
            f"QListWidget::item:hover {{ background: #46505E; }}"
            f"QListWidget::item:selected {{ background: {ACCENT}; color: black; }}")
        self.lst.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.lst.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        for v in values:
            it = QListWidgetItem(v)
            it.setTextAlignment(Qt.AlignCenter)
            self.lst.addItem(it)
            if v == current:
                self.lst.setCurrentItem(it)
        lay.addWidget(self.lst)
        fm = QFontMetrics(self.lst.font())
        row = fm.height() + 12
        w = max(cell_rect_global.width(),
                max([fm.horizontalAdvance(v) for v in values] or [0]) + 56)
        h = min(len(values), 12) * row + 12
        x = cell_rect_global.center().x() - w // 2
        y = cell_rect_global.bottom() + 3
        scr = self.screen().availableGeometry() if self.screen() else None
        if scr is not None:
            if y + h > scr.bottom():
                y = cell_rect_global.top() - h - 3
            x = max(scr.left(), min(x, scr.right() - w))
        self.setGeometry(x, y, w, h)
        self.lst.itemClicked.connect(self._pick)
        self.lst.itemActivated.connect(self._pick)
        if self.lst.currentItem():
            self.lst.scrollToItem(self.lst.currentItem(), QAbstractItemView.PositionAtCenter)
        self.show()
        self.lst.setFocus()

    def _pick(self, item):
        cb = self.on_pick
        self.close()
        if cb:
            cb(item.text())


# ------------------------------------------------- время «как в будильнике»
class WheelColumn(QWidget):
    """Барабан значений (часы или минуты): крутится колесом мыши или перетаскиванием,
    по кругу, останавливается точно на значении. Центральная строка - выбранная."""
    changed = Signal(int)
    ROWS = 5

    def __init__(self, values, index=0):
        super().__init__()
        from PySide6.QtCore import QVariantAnimation, QEasingCurve
        self.values = list(values)
        self.pos = float(index)                       # дробная позиция - для плавности
        self.font_big = QFont(); self.font_big.setPointSizeF(17); self.font_big.setBold(True)
        self.font_small = QFont(); self.font_small.setPointSizeF(12)
        self.row = QFontMetrics(self.font_big).height() + 10
        self.setFixedSize(QFontMetrics(self.font_big).horizontalAdvance("00") + 44,
                          self.row * self.ROWS)
        self.setCursor(Qt.OpenHandCursor)
        self.anim = QVariantAnimation(self, duration=180, easingCurve=QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._set_pos)
        self._drag = None

    def index(self):
        return int(round(self.pos)) % len(self.values)

    def value(self):
        return self.values[self.index()]

    def set_index(self, i):
        self.anim.stop()
        self.pos = float(i)
        self.update()

    def _set_pos(self, v):
        self.pos = float(v)
        self.update()

    def _snap(self, target):
        self.anim.stop()
        self.anim.setStartValue(self.pos)
        self.anim.setEndValue(float(target))
        self.anim.start()
        self.changed.emit(int(round(target)) % len(self.values))

    def wheelEvent(self, e):
        step = -1 if e.angleDelta().y() > 0 else 1
        base = self.anim.endValue() if self.anim.state() == self.anim.State.Running else self.pos
        self._snap(round(float(base)) + step)

    def mousePressEvent(self, e):
        self.anim.stop()
        self._drag = (e.position().y(), self.pos, e.position().y())
        self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self._drag:
            y0, p0, _ = self._drag
            self.pos = p0 - (e.position().y() - y0) / self.row
            self._drag = (y0, p0, e.position().y())
            self.update()

    def mouseReleaseEvent(self, e):
        if self._drag:
            y0, p0, _ = self._drag
            self._drag = None
            self.setCursor(Qt.OpenHandCursor)
            if abs(e.position().y() - y0) < 4:        # щелчок по строке - перейти к ней
                k = (e.position().y() - self.height() / 2) / self.row
                self._snap(round(self.pos + k))
            else:
                self._snap(round(self.pos))

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        h, w = self.height(), self.width()
        mid = h / 2
        band = QRectF(3, mid - self.row / 2, w - 6, self.row)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(ACCENT))
        p.drawRoundedRect(band, 8, 8)
        n = len(self.values)
        base = int(self.pos)
        for k in range(-3, 4):
            i = base + k
            y = mid + (i - self.pos) * self.row
            d = abs(i - self.pos)
            if d > 2.6:
                continue
            near = d < 0.5
            p.setFont(self.font_big if near else self.font_small)
            c = QColor("black") if near else QColor(TEXT)
            c.setAlphaF(1.0 if near else max(0.15, 1 - d / 2.6))
            p.setPen(c)
            p.drawText(QRectF(0, y - self.row / 2, w, self.row), Qt.AlignCenter, self.values[i % n])
        p.end()


class TimeWheels(QWidget):
    """Часы : минуты двумя барабанами."""

    def __init__(self, hh=9, mm=0, minute_step=5):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.step = minute_step
        self.h = WheelColumn([f"{i:02d}" for i in range(24)], hh)
        self.m = WheelColumn([f"{i:02d}" for i in range(0, 60, minute_step)], mm // minute_step)
        colon = QLabel(":")
        f = QFont(); f.setPointSizeF(17); f.setBold(True); colon.setFont(f)
        colon.setStyleSheet(f"color: {TEXT};")
        lay.addStretch(1)
        lay.addWidget(self.h); lay.addWidget(colon); lay.addWidget(self.m)
        lay.addStretch(1)

    def hm(self):
        return int(self.h.value()), int(self.m.value())

    def text(self):
        hh, mm = self.hm()
        return f"{hh:02d}:{mm:02d}"


class TimePopup(QFrame):
    """Всплывающий выбор времени барабанами (как в будильнике). on_pick('ЧЧ:ММ')."""

    def __init__(self, parent, anchor_rect_global, value="09:00", on_pick=None, minute_step=5):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.on_pick = on_pick
        self.setAttribute(Qt.WA_TranslucentBackground)
        outer = QVBoxLayout(self); outer.setContentsMargins(10, 10, 10, 10)
        body = QFrame(); body.setObjectName("tcard")
        body.setStyleSheet(f"QFrame#tcard {{ background: {PANEL}; border: 1px solid #555;"
                           f" border-radius: {RADIUS}px; }}")
        sh = QGraphicsDropShadowEffect(blurRadius=18, xOffset=0, yOffset=3)
        sh.setColor(QColor(0, 0, 0, 140)); body.setGraphicsEffect(sh)
        outer.addWidget(body)
        lay = QVBoxLayout(body); lay.setContentsMargins(12, 10, 12, 10)
        try:
            hh, mm = (int(x) for x in str(value).split(":")[:2])
        except ValueError:
            hh, mm = 9, 0
        self.wheels = TimeWheels(hh, mm - mm % minute_step, minute_step)
        lay.addWidget(self.wheels)
        ok = QPushButton("OK"); ok.clicked.connect(self._ok)
        lay.addWidget(ok, 0, Qt.AlignHCenter)
        self.adjustSize()
        x = anchor_rect_global.center().x() - self.width() // 2
        y = anchor_rect_global.bottom() - 6
        scr = self.screen().availableGeometry() if self.screen() else None
        if scr is not None and y + self.height() > scr.bottom():
            y = anchor_rect_global.top() - self.height() + 6
        self.move(x, y)
        self.show()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self._ok()
        else:
            super().keyPressEvent(e)

    def _ok(self):
        cb, text = self.on_pick, self.wheels.text()
        self.close()
        if cb:
            cb(text)


# --------------------------------------------------------------- календарь
class DatePopup(QFrame):
    """Всплывающий календарь (+ время). on_pick(text): '' - очистить."""

    def __init__(self, parent, global_pos, value="", with_time=False, on_pick=None,
                 allow_clear=True):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.on_pick, self.with_time = on_pick, with_time
        # окно прозрачное, внутри - скруглённая карточка (как панели программы)
        self.setAttribute(Qt.WA_TranslucentBackground)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 10, 10, 10)
        body = QFrame(); body.setObjectName("calcard")
        body.setStyleSheet(f"QFrame#calcard {{ background: {PANEL}; border: 1px solid #555;"
                           f" border-radius: {RADIUS}px; }}")
        shadow = QGraphicsDropShadowEffect(blurRadius=18, xOffset=0, yOffset=3)
        shadow.setColor(QColor(0, 0, 0, 140))
        body.setGraphicsEffect(shadow)
        outer.addWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(10, 8, 10, 10)
        self.cal = QCalendarWidget()
        self.cal.setGridVisible(False)
        self.cal.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)
        self.cal.setFirstDayOfWeek(Qt.Monday)
        self.cal.setHorizontalHeaderFormat(QCalendarWidget.ShortDayNames)
        head = QTextCharFormat(); head.setForeground(QColor("#9AA7B8")); head.setFontWeight(600)
        head.setBackground(QColor(PANEL))
        self.cal.setHeaderTextFormat(head)
        weekend = QTextCharFormat(); weekend.setForeground(QColor("#E58C8C"))
        for day in (Qt.Saturday, Qt.Sunday):
            self.cal.setWeekdayTextFormat(day, weekend)
        today_f = QTextCharFormat(); today_f.setFontWeight(800); today_f.setFontUnderline(True)
        self.cal.setDateTextFormat(QDate.currentDate(), today_f)
        self.cal.setMinimumSize(300, 230)
        d = tp_calc.parse_dt(value) or datetime.now()
        self.cal.setSelectedDate(QDate(d.year, d.month, d.day))
        lay.addWidget(self.cal)
        row = QHBoxLayout()
        self.time = None
        if with_time:                                    # время - барабанами под календарём
            self.time = TimeWheels(d.hour, d.minute - d.minute % 5)
            lay.addWidget(self.time)
        row.addStretch(1)
        today = QPushButton("Сегодня")
        today.clicked.connect(lambda: self.cal.setSelectedDate(QDate.currentDate()))
        row.addWidget(today)
        if allow_clear:
            clear = QPushButton("Очистить")
            clear.clicked.connect(lambda: self._done(""))
            row.addWidget(clear)
        ok = QPushButton("OK")
        ok.clicked.connect(self._ok)
        row.addWidget(ok)
        lay.addLayout(row)
        if not with_time:
            self.cal.activated.connect(lambda _d: self._ok())
            self.cal.clicked.connect(lambda _d: self._ok())
        self.adjustSize()
        scr = self.screen().availableGeometry() if self.screen() else None
        pos = QPoint(global_pos) - QPoint(10, 6)            # поправка на поле под тень
        if scr is not None:
            if pos.y() + self.height() > scr.bottom():
                pos.setY(max(scr.top(), pos.y() - self.height() - 30))
            pos.setX(min(pos.x(), scr.right() - self.width()))
        self.move(pos)
        self.show()

    def _ok(self):
        q = self.cal.selectedDate()
        d = datetime(q.year(), q.month(), q.day())
        if self.time is not None:
            hh, mm = self.time.hm()
            d = d.replace(hour=hh, minute=mm)
            self._done(tp_calc.fmt_dt(d))
        else:
            self._done(d.strftime(tp_calc.DATE_FMT))

    def _done(self, text):
        cb = self.on_pick
        self.close()
        if cb:
            cb(text)


# ================================================================== плитки
class TileFlow(QWidget):
    """
    Поток плиток, нарисованный на одной поверхности (QPainter): заголовки партий
    и скруглённые плитки. Прокрутка и перекладка по ширине - без пересоздания виджетов.
    """
    clicked = Signal(int, str)            # item_id, "" / "ctrl" / "shift"
    double = Signal(int)
    context = Signal(int, QPoint)
    area_context = Signal(object, QPoint)  # batch_id или None

    TW, TH, GAP = 118, 100, 6

    def __init__(self):
        super().__init__()
        self.blocks = []                  # [(batch_id, header, [spec])]
        self.specs = {}
        self.rects, self.heads = {}, []
        self.selected, self.multi = None, set()
        self.note = ""
        self.setMouseTracking(True)
        self.f_head = QFont(); self.f_head.setBold(True); self.f_head.setPointSizeF(10.5)
        self.f_num = QFont(); self.f_num.setBold(True); self.f_num.setPointSizeF(10.5)
        self.f_small = QFont(); self.f_small.setPointSizeF(8.2)

    def set_blocks(self, blocks, note=""):
        self.blocks, self.note = blocks, note
        self.specs = {s["id"]: s for _b, _h, specs in blocks for s in specs}
        self._layout()
        self.update()

    def update_spec(self, spec):
        if spec["id"] in self.specs:
            self.specs[spec["id"]].update(spec)
            self.update()

    def order(self):
        return [s["id"] for _b, _h, specs in self.blocks for s in specs]

    def _cols(self):
        return max(1, min(8, (self.width() - 8 + self.GAP) // (self.TW + self.GAP)))

    def _layout(self):
        self.rects, self.heads = {}, []
        y, cols = 4, self._cols()
        fh = QFontMetrics(self.f_head).height()
        for batch_id, head, specs in self.blocks:
            y += 10
            self.heads.append((batch_id, head, y, fh))
            y += fh + 4
            for k, s in enumerate(specs):
                r, c = divmod(k, cols)
                self.rects[s["id"]] = QRectF(3 + c * (self.TW + self.GAP),
                                             y + r * (self.TH + self.GAP), self.TW, self.TH)
            y += ((len(specs) + cols - 1) // cols) * (self.TH + self.GAP)
        self.setMinimumHeight(y + 12)

    def resizeEvent(self, e):
        self._layout()
        super().resizeEvent(e)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        clip = QRectF(ev.rect())
        if self.note and not self.blocks:
            p.setPen(QColor(TEXT))
            p.drawText(self.rect().adjusted(0, 20, 0, 0), Qt.AlignHCenter | Qt.AlignTop, self.note)
        p.setFont(self.f_head)
        p.setPen(QColor(TEXT))
        fm = QFontMetrics(self.f_head)
        for _b, head, y, fh in self.heads:
            if y + fh >= clip.top() and y <= clip.bottom():
                p.drawText(6, int(y + fm.ascent()), head)
        for item_id, r in self.rects.items():
            if not r.intersects(clip):
                continue
            s = self.specs[item_id]
            if item_id == self.selected:
                pen = QPen(QColor("#C00000"), 3)
            elif item_id in self.multi:
                pen = QPen(QColor("#E07B00"), 3)
            elif s["planned"]:
                pen = QPen(QColor("#2F5597"), 2)
            else:
                pen = QPen(QColor("#7F7F7F"), 1)
            p.setPen(pen)
            p.setBrush(QColor(s["color"]))
            p.drawRoundedRect(r.adjusted(1.5, 1.5, -1.5, -1.5), 10, 10)
            y = r.top() + 8
            for k, (text, fg) in enumerate(s["lines"][:5]):
                f = self.f_num if k == 0 else self.f_small
                p.setFont(f)
                p.setPen(QColor(fg))
                fmm = QFontMetrics(f)
                p.drawText(int(r.left() + 9), int(y + fmm.ascent()),
                           fmm.elidedText(text, Qt.ElideRight, int(r.width() - 14)))
                y += fmm.height() + (3 if k == 0 else 0)
        p.end()

    # ------------------------------------------------------------ события
    def _hit(self, pos):
        for i, r in self.rects.items():
            if r.contains(pos):
                return i
        return None

    def _batch_at(self, y):
        best = None
        for b, _h, hy, _fh in self.heads:
            if hy <= y:
                best = b
        return best

    def mousePressEvent(self, e):
        i = self._hit(e.position())
        gp = e.globalPosition().toPoint()
        if e.button() == Qt.RightButton:
            if i is None:
                self.area_context.emit(self._batch_at(e.position().y()), gp)
            else:
                self.context.emit(i, gp)
            return
        if i is None or e.button() != Qt.LeftButton:
            return
        m = e.modifiers()
        mode = "ctrl" if m & Qt.ControlModifier else "shift" if m & Qt.ShiftModifier else ""
        self.clicked.emit(i, mode)

    def mouseDoubleClickEvent(self, e):
        i = self._hit(e.position())
        if i is not None:
            self.double.emit(i)

    def mouseMoveEvent(self, e):
        self.setCursor(Qt.PointingHandCursor if self._hit(e.position()) is not None
                       else Qt.ArrowCursor)

    def rect_of(self, item_id):
        return self.rects.get(item_id)
