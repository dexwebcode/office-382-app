// Константы предметной области (порт db.py / lifecycle.py / tp_calc.py).

// имя, цвет плитки/строки, итоговый (1) или «в наличии» (0)
export const DEFAULT_STATUSES: Array<[string, string, number]> = [
  ["План", "#EAF1FB", 0],
  ["В работе", "#FFF2CC", 0],
  ["Отверждение", "#DDEBF7", 0],
  ["В наличии", "#FFFFFF", 0],
  ["Идёт на Лунь", "#BDD7EE", 1],
  ["Успешно отработал", "#C6E0B4", 1],
  ["Тест", "#F8CBAD", 1],
  ["Брак", "#BFBFBF", 1],
  ["Разделено", "#D9D2E9", 1],
  ["Авария", "#FF8080", 1],
  ["Утилизирован", "#D9C3A5", 1],
  ["Отгружено", "#D0E0E3", 1],
  ["Стенд — успешно", "#C6E0B4", 1],
  ["ЛИ — успешно", "#A9D08E", 1],
];

export const FIELD_TYPES = [
  "текст",
  "число",
  "дата",
  "дата-время",
  "список",
  "марка",
  "ответственный",
  "руководитель",
];

export const GROUPS = ["до", "после", "сборка", "применение", "доп"] as const;
export const GROUP_TITLES: Record<string, string> = {
  до: "До отверждения",
  после: "После отверждения",
  сборка: "Сборка",
  применение: "Применение",
  доп: "Доп. (скрыто)",
};

export const DEFAULT_RECIPES = Array.from({ length: 8 }, (_, i) => `НЕВА-3.${i + 1}`).concat(
  "НЕВА-KCl",
);
export const DEFAULT_TEMPERATURE = "85";
export const NOMINAL_MASS: Record<string, number> = { Паркер: 1264, Подельник: 2066 };

// колонки, которые программа считает сама
export const CALC_FIELDS: Record<string, string> = {
  cure_start: "Начало отверждения",
  cure_end: "Конец отверждения",
  cure_hours: "Отверждение, часов",
  pct_nominal: "% от расчётного",
  pct_short: "% итогового недовеса",
};
export const CALC_LOCKED = new Set(Object.values(CALC_FIELDS));

export const DATE_TYPES = ["дата", "дата-время"];

// Жизненный цикл
export const PLAN = "План";
export const WORK = "В работе";
export const CURE = "Отверждение";
export const STOCK = "В наличии";
export const DEFECT = "Брак";
export const SHIPPED = "Отгружено";
export const CRASH = "Авария";
export const SCRAP = "Утилизирован";
export const STAND_OK = "Стенд — успешно";
export const FLIGHT_OK = "ЛИ — успешно";
export const LOCK_MARK = " 🔒";

export const DEFAULT_MIN_CURE = 140.0;
export const DEFAULT_TARGET_CURE = 150.0;

// насыщенные цвета точек на графике
export const POINT_COLORS: Record<string, string> = {
  План: "#A6A6A6",
  "В работе": "#BF9000",
  Отверждение: "#5BC0BE",
  "В наличии": "#F2C14E",
  "Идёт на Лунь": "#2F75D0",
  "Успешно отработал": "#2E9E44",
  Тест: "#E8743B",
  Брак: "#8C8C8C",
  Разделено: "#8E5CC6",
  Авария: "#D62728",
  Утилизирован: "#8C5A2B",
  Использован: "#17BECF",
  Отгружено: "#2CA7A0",
  "Стенд — успешно": "#2E9E44",
  "ЛИ — успешно": "#9ACD32",
  "Стенд — нештатно": "#FF6F91",
  "ЛИ — детонация": "#B2182B",
};

// подпись этапа на плитке — цвет по первому слову
export const SUB_COLORS: Record<string, string> = {
  План: "#2F5597",
  ТП: "#C55A11",
  "В работе": "#C55A11",
  "Отв.": "#2F5597",
  Отверждение: "#2F5597",
  Готово: "#548235",
};

export function subColor(text: string): string {
  for (const [key, color] of Object.entries(SUB_COLORS)) {
    if (text.startsWith(key)) return color;
  }
  return "#404040";
}
