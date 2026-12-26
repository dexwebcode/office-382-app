// Единая точка входа в команды. Потребитель пишет
//   import { deleteSelected, addProject } from "../services/state/commands";
// и не выбирает, в каком из модулей лежит функция, — расхождение деталей за
// барелем. Порядок строк не важен: это только перепоставка имён.

export * from "./shared";
export * from "./projects";
export * from "./excel";
export * from "./items";
export * from "./tp";

// Строку ниже включишь, когда в ./settings появится хотя бы один export
// (исторические команды types, data и settings): пустой .ts-файл модулем не
// считается, и export * от него — ошибка типов, а не «ничего не экспортируется».
// export * from "./settings";
