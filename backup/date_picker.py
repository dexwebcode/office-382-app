# -*- coding: utf-8 -*-
"""
Календарь в стилистике приложения (CTk, серый + lightsteelblue).

    DatePicker(master, x, y, value="28.10.2026 09:00", with_time=True,
               on_pick=lambda text: ...)

Открывается всплывающим окном у точки (x, y) экрана. Клик по дню выбирает дату
(для «дата-время» - ещё время внизу и «OK»). «Сегодня», «Очистить», Esc - закрыть.
"""

import calendar
import tkinter as tk
from datetime import datetime, date

import customtkinter

import tp_calc

MONTHS = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август",
          "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"]
WEEK = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
HOURS = [f"{h:02d}" for h in range(24)]
MINUTES = [f"{m:02d}" for m in range(0, 60, 5)]
ACCENT = "lightsteelblue"


class DatePicker(customtkinter.CTkToplevel):

    def __init__(self, master, x, y, value="", with_time=False, on_pick=None,
                 allow_clear=True):
        super().__init__(master)
        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.on_pick = on_pick
        self.with_time = with_time
        current = tp_calc.parse_dt(value)
        self.selected = current.date() if current else None
        base = current or datetime.now().replace(hour=9, minute=0)
        self.year, self.month = base.year, base.month

        frame = customtkinter.CTkFrame(self, corner_radius=10, border_width=1,
                                       border_color=("gray60", "gray35"))
        frame.pack(fill="both", expand=True)
        head = customtkinter.CTkFrame(frame, fg_color="transparent")
        head.pack(fill="x", padx=8, pady=(8, 4))
        customtkinter.CTkButton(head, text="◀", width=30, height=26,
                                command=lambda: self._shift(-1)).pack(side="left")
        self.title_lbl = customtkinter.CTkLabel(head, text="", font=("", 14, "bold"))
        self.title_lbl.pack(side="left", expand=True)
        customtkinter.CTkButton(head, text="▶", width=30, height=26,
                                command=lambda: self._shift(1)).pack(side="right")

        self.grid_frame = customtkinter.CTkFrame(frame, fg_color="transparent")
        self.grid_frame.pack(padx=8)
        for c, name in enumerate(WEEK):
            customtkinter.CTkLabel(self.grid_frame, text=name, width=34, height=20,
                                   text_color="#C0504D" if c >= 5 else None).grid(row=0, column=c)
        self.day_buttons = []
        for r in range(6):
            row = []
            for c in range(7):
                b = customtkinter.CTkButton(self.grid_frame, text="", width=34, height=28,
                                            corner_radius=6, border_width=0)
                b.grid(row=r + 1, column=c, padx=1, pady=1)
                row.append(b)
            self.day_buttons.append(row)

        if with_time:
            trow = customtkinter.CTkFrame(frame, fg_color="transparent")
            trow.pack(pady=(6, 0))
            customtkinter.CTkLabel(trow, text="Время").pack(side="left", padx=(0, 6))
            self.hour = customtkinter.CTkOptionMenu(trow, values=HOURS, width=62, height=26)
            self.hour.set(f"{base.hour:02d}")
            self.hour.pack(side="left")
            customtkinter.CTkLabel(trow, text=":").pack(side="left", padx=2)
            minute = base.minute - base.minute % 5
            self.minute = customtkinter.CTkOptionMenu(trow, values=MINUTES, width=62, height=26)
            self.minute.set(f"{minute:02d}")
            self.minute.pack(side="left")

        bottom = customtkinter.CTkFrame(frame, fg_color="transparent")
        bottom.pack(fill="x", padx=8, pady=8)
        customtkinter.CTkButton(bottom, text="Сегодня", width=80, height=26,
                                command=self._today).pack(side="left")
        if allow_clear:
            customtkinter.CTkButton(bottom, text="Очистить", width=80, height=26,
                                    command=lambda: self._finish("")).pack(side="left", padx=4)
        if with_time:
            customtkinter.CTkButton(bottom, text="OK", width=60, height=26,
                                    fg_color=ACCENT, text_color="black",
                                    command=self._ok).pack(side="right")
        self.bind("<Escape>", lambda _e: self.destroy())
        self._draw()
        self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"+{max(0, min(x, sw - w - 4))}+{max(0, min(y, sh - h - 40))}")
        self.deiconify()
        self.after(50, self._grab)

    def _grab(self):
        try:
            self.focus_force()
            self.grab_set()
        except tk.TclError:
            pass
        # клик мимо календаря - закрыть
        self.bind("<Button-1>", self._outside, add="+")

    def _outside(self, event):
        x, y = event.x_root, event.y_root
        if not (self.winfo_rootx() <= x <= self.winfo_rootx() + self.winfo_width()
                and self.winfo_rooty() <= y <= self.winfo_rooty() + self.winfo_height()):
            self.destroy()

    # ------------------------------------------------------------- отрисовка
    def _shift(self, delta):
        m = self.month + delta
        self.year += (m - 1) // 12
        self.month = (m - 1) % 12 + 1
        self._draw()

    def _draw(self):
        self.title_lbl.configure(text=f"{MONTHS[self.month - 1]} {self.year}")
        today = date.today()
        weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(self.year, self.month)
        while len(weeks) < 6:
            last = weeks[-1][-1]
            weeks.append([date.fromordinal(last.toordinal() + i) for i in range(1, 8)])
        for r, week in enumerate(weeks[:6]):
            for c, d in enumerate(week):
                b = self.day_buttons[r][c]
                other = d.month != self.month
                weekend = c >= 5 or d in tp_calc.HOLIDAYS
                if d == self.selected:
                    fg, tc = ACCENT, "black"
                else:
                    fg = "transparent"
                    tc = ("gray60" if other else ("#C0504D" if weekend else ("black", "white")))
                b.configure(text=str(d.day), fg_color=fg, text_color=tc,
                            border_width=2 if d == today else 0,
                            border_color=ACCENT,
                            command=lambda dd=d: self._pick(dd))

    # --------------------------------------------------------------- выбор
    def _pick(self, d):
        self.selected = d
        if self.with_time:
            if d.month != self.month:
                self.year, self.month = d.year, d.month
            self._draw()
        else:
            self._finish(d.strftime(tp_calc.DATE_FMT))

    def _today(self):
        t = date.today()
        self.year, self.month = t.year, t.month
        self._pick(t)

    def _ok(self):
        if self.selected is None:
            self.selected = date.today()
        self._finish(f"{self.selected:%d.%m.%Y} {self.hour.get()}:{self.minute.get()}")

    def _finish(self, text):
        callback = self.on_pick
        self.destroy()
        if callback:
            callback(text)


def pick_for_widget(widget, value="", with_time=False, on_pick=None):
    """Открыть календарь под виджетом."""
    x = widget.winfo_rootx()
    y = widget.winfo_rooty() + widget.winfo_height()
    return DatePicker(widget.winfo_toplevel(), x, y, value, with_time, on_pick)
