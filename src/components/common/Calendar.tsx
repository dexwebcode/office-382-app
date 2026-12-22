// Календарь в стиле приложения (порт date_picker.py): месяц, стрелки, сегодня,
// очистить, время для дата-время, выходные красным, Esc — закрыть.

import { useEffect, useMemo, useRef, useState } from "react";
import { formatDate, parseDt, WEEKDAYS } from "../../core/datetime";
import { HOLIDAYS } from "../../core/tpCalc";

interface Props {
  value: string;
  withTime?: boolean;
  allowClear?: boolean;
  onPick: (text: string) => void;
  onClose: () => void;
}

const TIMES = Array.from({ length: 13 }, (_, i) => `${String(i + 7).padStart(2, "0")}:00`).concat([
  "08:30",
  "09:30",
  "13:30",
]);

export function CalendarPopover({ value, withTime, allowClear = true, onPick, onClose }: Props) {
  const parsed = parseDt(value);
  const [view, setView] = useState(() => {
    const d = parsed ?? new Date();
    return { y: d.getFullYear(), m: d.getMonth() };
  });

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const cells = useMemo(() => {
    const first = new Date(view.y, view.m, 1);
    const startDow = (first.getDay() + 6) % 7; // пн=0
    const daysInMonth = new Date(view.y, view.m + 1, 0).getDate();
    const today = new Date();
    const out: Array<{ d: Date; off: boolean }> = [];
    for (let i = 0; i < startDow; i++) {
      out.push({ d: new Date(view.y, view.m, -startDow + i + 1), off: true });
    }
    for (let day = 1; day <= daysInMonth; day++) out.push({ d: new Date(view.y, view.m, day), off: false });
    while (out.length % 7 !== 0) out.push({ d: new Date(view.y, view.m + 1, out.length - daysInMonth - startDow + 1), off: true });
    void today;
    return out;
  }, [view]);

  const monthNames = [
    "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
    "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
  ];

  const pickDay = (d: Date) => {
    const base = parsed ?? new Date();
    const nd = new Date(d.getFullYear(), d.getMonth(), d.getDate(), base.getHours(), base.getMinutes());
    onPick(formatDate(nd));
  };

  return (
    <div className="cal-pop" onClick={(e) => e.stopPropagation()}>
      <div className="cal-head">
        <button className="btn small" onClick={() => setView((v) => (v.m === 0 ? { y: v.y - 1, m: 11 } : { y: v.y, m: v.m - 1 }))}>
          ◀
        </button>
        <b>
          {monthNames[view.m]} {view.y}
        </b>
        <button className="btn small" onClick={() => setView((v) => (v.m === 11 ? { y: v.y + 1, m: 0 } : { y: v.y, m: v.m + 1 }))}>
          ▶
        </button>
      </div>
      <div className="cal-grid">
        {WEEKDAYS.map((w) => (
          <div key={w} className="dow">
            {w}
          </div>
        ))}
        {cells.map((c, i) => {
          const isWeekend = c.d.getDay() === 0 || c.d.getDay() === 6;
          const isHoliday = HOLIDAYS.has(formatDate(c.d));
          const today = new Date();
          const isToday = c.d.toDateString() === today.toDateString();
          const isPicked = parsed !== null && c.d.toDateString() === parsed.toDateString();
          return (
            <button
              key={i}
              className={[
                c.off ? "off" : "",
                isWeekend || isHoliday ? "weekend" : "",
                isToday ? "today" : "",
                isPicked ? "picked" : "",
              ].join(" ")}
              onClick={() => {
                if (c.off) {
                  setView({ y: c.d.getFullYear(), m: c.d.getMonth() });
                  return;
                }
                pickDay(c.d);
              }}
            >
              {c.d.getDate()}
            </button>
          );
        })}
      </div>
      {withTime && (
        <div className="cal-time">
          <select
            value={parsed ? `${String(parsed.getHours()).padStart(2, "0")}:${String(parsed.getMinutes()).padStart(2, "0")}` : "09:00"}
            onChange={(e) => {
              const [h, m] = e.target.value.split(":").map(Number);
              const d = parsed ?? new Date();
              d.setHours(h, m, 0, 0);
              onPick(formatDate(d));
            }}
          >
            {TIMES.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
        </div>
      )}
      <div style={{ display: "flex", gap: 6, marginTop: 6 }}>
        <button
          className="btn small"
          onClick={() => {
            const now = new Date();
            const d = withTime ? new Date(now.getFullYear(), now.getMonth(), now.getDate(), now.getHours(), now.getMinutes()) : now;
            onPick(withTime ? `${formatDate(d)} ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}` : formatDate(d));
          }}
        >
          Сегодня
        </button>
        {allowClear && (
          <button className="btn small" onClick={() => { onPick(""); onClose(); }}>
            Очистить
          </button>
        )}
        <button className="btn small" style={{ marginLeft: "auto" }} onClick={onClose}>
          Готово
        </button>
      </div>
    </div>
  );
}

/** Поле даты с кнопкой-календарём (для строк таблицы и диалогов). */
export function DateField({
  value,
  withTime = false,
  onSave,
  disabled,
}: {
  value: string;
  withTime?: boolean;
  onSave: (text: string) => void;
  disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [anchor, setAnchor] = useState<{ x: number; y: number } | null>(null);
  const btnRef = useRef<HTMLButtonElement>(null);
  return (
    <span style={{ position: "relative", display: "inline-flex", width: "100%" }}>
      <input
        type="text"
        value={value}
        disabled={disabled}
        style={{ width: "100%" }}
        onChange={(e) => onSave(e.target.value)}
        onBlur={() => setOpen(false)}
        title="Дата в формате дд.мм.гггг [чч:мм]"
      />
      <button
        ref={btnRef}
        type="button"
        className="btn small"
        style={{ border: "none", background: "none", padding: "0 2px" }}
        onMouseDown={(e) => {
          e.preventDefault();
          if (btnRef.current) {
            const r = btnRef.current.getBoundingClientRect();
            const popW = 252;
            const popH = 300;
            setAnchor({
              x: Math.min(r.left, window.innerWidth - popW - 10),
              y: Math.min(r.bottom + 4, window.innerHeight - popH - 10),
            });
          }
          setOpen((o) => !o);
        }}
        title="Календарь"
      >
        📅
      </button>
      {open && anchor && (
        <div style={{ position: "fixed", left: anchor.x, top: anchor.y, zIndex: 950 }}>
          <CalendarPopover
            value={value}
            withTime={withTime}
            onPick={(text) => {
              onSave(text);
              if (!withTime) setOpen(false);
            }}
            onClose={() => setOpen(false)}
          />
        </div>
      )}
    </span>
  );
}
