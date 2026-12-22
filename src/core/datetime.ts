// Работа с датами в форматах приложения: «dd.MM.yyyy» и «dd.MM.yyyy HH:mm».
// Все вычисления — в локальном времени браузера (как datetime.now() в оригинале).

export const DATE_FMT = "dd.MM.yyyy";
export const DATETIME_FMT = "dd.MM.yyyy HH:mm";

const pad = (n: number, w = 2) => String(n).padStart(w, "0");

export function formatDate(d: Date): string {
  return `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()}`;
}

export function formatDateTime(d: Date): string {
  return `${formatDate(d)} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** Как tp_calc.fmt_dt: дата-время, если есть часы/минуты, иначе просто дата. */
export function fmtDt(value: Date | null | undefined, withTime = true): string {
  if (!value) return "";
  if (withTime && (value.getHours() || value.getMinutes())) return formatDateTime(value);
  return formatDate(value);
}

const RE_DATETIME = /^(\d{1,2})\.(\d{1,2})\.(\d{4})(?:[ T](\d{1,2}):(\d{2})(?::(\d{2}))?)?$/;
const RE_ISO = /^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2})(?::(\d{2}))?)?$/;

/** Разбор «dd.MM.yyyy[ HH:mm]» / ISO в локальное время; null, если не распознано. */
export function parseDt(text: Date | string | null | undefined): Date | null {
  if (text instanceof Date) return isNaN(text.getTime()) ? null : text;
  if (!text) return null;
  const s = String(text).trim();
  let m = RE_DATETIME.exec(s);
  if (m) {
    const d = new Date(
      +m[3],
      +m[2] - 1,
      +m[1],
      m[4] !== undefined ? +m[4] : 0,
      m[5] !== undefined ? +m[5] : 0,
      m[6] !== undefined ? +m[6] : 0,
    );
    return isNaN(d.getTime()) ? null : d;
  }
  m = RE_ISO.exec(s);
  if (m) {
    const d = new Date(
      +m[1],
      +m[2] - 1,
      +m[3],
      m[4] !== undefined ? +m[4] : 0,
      m[5] !== undefined ? +m[5] : 0,
      m[6] !== undefined ? +m[6] : 0,
    );
    return isNaN(d.getTime()) ? null : d;
  }
  const d = new Date(s);
  return isNaN(d.getTime()) ? null : d;
}

/** Дата в формате dd.MM.yyyy для сравнения дат. */
export function dateKey(d: Date): string {
  return formatDate(d);
}

/** «сейчас» с нулевыми секундами (как lifecycle.now()). */
export function nowRounded(): Date {
  const d = new Date();
  d.setSeconds(0, 0);
  return d;
}

export function nowIso(withMillis = false): string {
  const d = new Date();
  const base = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(
    d.getHours(),
  )}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  return withMillis ? `${base}.${pad(d.getMilliseconds(), 3)}` : base;
}

export function hoursBetween(a: Date, b: Date): number {
  return Math.round(((b.getTime() - a.getTime()) / 3600000) * 10) / 10;
}

export function addHours(d: Date, h: number): Date {
  return new Date(d.getTime() + h * 3600000);
}

export function addDays(d: Date, n: number): Date {
  const r = new Date(d);
  r.setDate(r.getDate() + n);
  return r;
}

export const WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];

export function dayLabel(d: Date): string {
  const today = new Date();
  const t0 = new Date(today.getFullYear(), today.getMonth(), today.getDate());
  const d0 = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const diff = Math.round((d0.getTime() - t0.getTime()) / 86400000);
  const tail = diff === 0 ? " (сегодня)" : diff === 1 ? " (завтра)" : "";
  return `${WEEKDAYS[(d.getDay() + 6) % 7]} ${formatDate(d)}${tail}`;
}

export function shortDay(d: Date): string {
  return `${WEEKDAYS[(d.getDay() + 6) % 7]} ${formatDate(d)}`;
}

export function parseNum(v: unknown, def = 0): number {
  const n = parseFloat(String(v ?? "").replace(",", "."));
  return isNaN(n) ? def : n;
}
