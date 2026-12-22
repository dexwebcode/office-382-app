import customtkinter
from tkinter import messagebox as mb
from tkinter import ttk, font
import re
import math
import numpy as np
import tkinter as tk
try:
    from files_to_ui import add_functions_to_ui as ui
except ModuleNotFoundError:
    import add_functions_to_ui as ui

class EditableTabel(ttk.Treeview):

    def __init__(self,
                master: customtkinter.CTk = None,
                combobox_fields_list: list | None = None,
                combo_values_list: list | None = None,
                cols_not_to_modify: list | None = None,
                text_columns: list | None = None,
                **kw):
        '''
        Класс-предок от ttk.Treeview, имеет все те же методы и способы настройки.

        Единая система координат: И строки, И столбцы нумеруются с нуля.
            combobox_fields_list - список ячеек [строка, столбец] с выпадающим
                                   списком вместо поля ввода;
            combo_values_list    - значения для этих ячеек, в том же порядке;
            cols_not_to_modify   - номера столбцов, запрещённых для правки;
            text_columns         - номера столбцов, где допустим текст
                                   (в остальных значение обязано быть числом).
        '''
        super().__init__(master, **kw)
        # ячейки с выпадающим списком: [строка, столбец], нумерация с нуля
        self.combobox_fields_list = [list(cell) for cell in (combobox_fields_list or [])]
        # Храним независимую копию, чтобы не изменять исходный список пользователя.
        self.combo_values_list = [list(row) for row in (combo_values_list or [])] # Список значений для вставки в поля комбо
        # столбцы, запрещённые для редактирования, нумерация с нуля
        self.cols_not_to_modify = list(cols_not_to_modify or [])
        # столбцы, где значение не обязано быть числом
        self.text_columns = list(text_columns or [])
        # столбцы, которые допустимо очистить пустым вводом
        self.allow_empty_columns = []
        #
        self.transfer_num_to_str()
        self.EntryPopup = customtkinter.CTkEntry(self, border_width=0,
                                                corner_radius=0,
                                                justify='center')
        self.ComboboxPopup = customtkinter.CTkOptionMenu(self,
                                                         text_color=ui.AdditionalFunctions.get_text_theme_color(master),
                                                         command=self.on_choose)
        self.some_popup = self.EntryPopup
        #
        self.configure(yscrollcommand=self.custom_scroll)
        #
        self.EntryPopup.bind('<Key>', self.move_and_save)
        self.ComboboxPopup.bind('<Key>', self.move_and_save)
        # Поле ввода закрывается само, как только теряет фокус или таблица
        # уходит с экрана: иначе оно оставалось висеть поверх интерфейса и
        # ездило по окну вместе с прокруткой и переключением вкладок.
        entry = getattr(self.EntryPopup, '_entry', self.EntryPopup)
        entry.bind('<FocusOut>', self._on_popup_focus_out, add='+')
        self.EntryPopup.bind('<FocusOut>', self._on_popup_focus_out, add='+')
        entry.bind('<Escape>', lambda _event: self.cancel_popups(), add='+')
        self.EntryPopup.bind('<Escape>', lambda _event: self.cancel_popups(),
                             add='+')
        self.bind('<Escape>', lambda _event: self.cancel_popups(), add='+')
        self.bind('<Unmap>', lambda _event: self.cancel_popups(), add='+')
        self.ComboboxPopup._set_scaling(1, 1)
        #
        self.bind('<Button-1>',
                        lambda event: self.get_click_info(event, 0))
        self.bind('<Double-Button-1>',
                        lambda event: self.get_click_info(event, 1))
        # self.bind('<Leave>',
        #                 lambda event: self.leave_event1(event))
        # self.ComboboxPopup.bind('<Leave>',
        #         lambda event: self.leave_event(event))
        # функции вызова поля
        # его удаления
        # проверки области которая выбрана в таблице
        self.row_id = ""
        self.col_id = ""
        self.ind_click = 0
        # запреты на уровне ОТДЕЛЬНЫХ ячеек: {row_id: {номера столбцов}}
        self.locked_cells = {}
        # объединённые ячейки: {row_id: (первый столбец, последний, текст,
        # выравнивание, редактируемая)} и накладки поверх них
        self._merges = {}
        self._merge_labels = {}
        self.bind('<Configure>', lambda _event: self.after_idle(self._redraw_merges),
                  add='+')
        self.bind('<ButtonRelease-1>',
                  lambda _event: self.after_idle(self._redraw_merges), add='+')

    @staticmethod
    def _col_index(column_id):
        '''Номер столбца (с нуля) из идентификатора вида "#3".'''
        return int(str(column_id).replace('#', '')) - 1

    #: значение-заглушка: такие ячейки не редактируются вовсе
    LOCKED_MARK = '-'

    def _is_locked(self, col_index, row_id=None):
        '''
        Ячейка запрещена для редактирования?

        Запрет даёт либо столбец из cols_not_to_modify, либо сама ячейка:
        прочерк означает "к этой строке не относится" (масса шашки не имеет
        смещения, время - направления порога), и открывать над ним поле
        ввода незачем.
        '''
        if col_index in self.cols_not_to_modify:
            return True
        if row_id is None or not self.exists(row_id):
            return False
        if col_index in self.locked_cells.get(row_id, ()):
            return True
        values = self.item(row_id, 'values')
        return (col_index < len(values)
                and str(values[col_index]).strip() == self.LOCKED_MARK)

    # ------------------------------------------------------------------ #
    # Объединение ячеек
    # ------------------------------------------------------------------ #
    def merge_cells(self, row_id, first, last, text='', anchor='center',
                    editable=False):
        """
        Объединяет ячейки одной строки со столбца first по last.

        ttk.Treeview объединять ячейки не умеет, поэтому поверх диапазона
        кладётся метка во всю его ширину: выглядит и ведёт себя как одна
        длинная ячейка. Метка сама следит за шириной колонок и прокруткой.
        editable=True - двойной клик по ней открывает поле ввода на всю
        ширину объединения, значение сохраняется в столбец first.
        """
        self._merges[row_id] = (int(first), int(last), text, anchor,
                                bool(editable))
        self._redraw_merges()

    def clear_merges(self):
        """Снимает все объединения. Обязателен при перезаполнении таблицы."""
        for label in self._merge_labels.values():
            try:
                label.destroy()
            except Exception:
                pass
        self._merges = {}
        self._merge_labels = {}

    def _merge_style(self):
        """Цвета и шрифт берём из стиля самой таблицы, чтобы не расходиться."""
        style = ttk.Style()
        name = getattr(self, 'name', 'Treeview')
        return (style.lookup(name, 'background') or 'gray17',
                style.lookup(name, 'foreground') or 'white',
                style.lookup(name, 'font') or ('Recoleta', -14))

    def _make_merge_label(self, row_id):
        background, foreground, font = self._merge_style()
        label = tk.Label(self, background=background, foreground=foreground,
                         font=font, borderwidth=0, highlightthickness=0)
        label.bind('<Double-Button-1>',
                   lambda _event, item=row_id: self._merge_double_click(item))
        self._merge_labels[row_id] = label
        return label

    def _merge_double_click(self, row_id):
        """Двойной клик по объединённой ячейке - правка, если разрешена."""
        merge = self._merges.get(row_id)
        if not merge or not merge[4] or not self.exists(row_id):
            return 'break'
        event = self.get_cell_center_event(row_id, '#%d' % (merge[0] + 1))
        if event is None:
            return 'break'
        return self.get_click_info(event, 1)

    def _redraw_merges(self):
        """Ставит накладки на место: после прокрутки, ресайза, смены колонок."""
        if not self._merges:
            return
        background, foreground, font = self._merge_style()
        for row_id, (first, last, text, anchor, _editable) in self._merges.items():
            label = self._merge_labels.get(row_id)
            if label is None:
                label = self._make_merge_label(row_id)
            if not self.exists(row_id):
                label.place_forget()
                continue
            if self.ind_click and self.row_id == row_id:
                # строку правят: накладка легла бы поверх поля ввода
                label.place_forget()
                continue
            box_first = self.bbox(row_id, '#%d' % (first + 1))
            box_last = self.bbox(row_id, '#%d' % (last + 1))
            if not box_first or not box_last:
                label.place_forget()       # строка вне видимой области
                continue
            x0, y0, _width, height = box_first
            x1, _y, width_last, _h = box_last
            label.configure(text=text, anchor=anchor, background=background,
                            foreground=foreground, font=font)
            label.place(x=x0, y=y0, width=(x1 + width_last) - x0, height=height)

    def _merge_span_bbox(self, row_id):
        """Габариты объединения строки целиком или None."""
        merge = self._merges.get(row_id)
        if not merge:
            return None
        box_first = self.bbox(row_id, '#%d' % (merge[0] + 1))
        box_last = self.bbox(row_id, '#%d' % (merge[1] + 1))
        if not box_first or not box_last:
            return None
        x0, y0, _w, height = box_first
        x1, _y, width_last, _h = box_last
        return x0, y0, (x1 + width_last) - x0, height

    def lock_cells(self, row_id, columns):
        """
        Запрещает править перечисленные ячейки одной строки.

        Нужно для строк-заголовков и строк с одним значением на всю ширину:
        ttk.Treeview не умеет объединять ячейки, поэтому "длинная ячейка"
        делается так - значение в одном столбце, остальные пусты и закрыты
        для правки, чтобы по ним нельзя было кликнуть.
        """
        self.locked_cells[row_id] = set(int(index) for index in columns)

    def clear_cell_locks(self):
        """Сбрасывает запреты (строки пересоздаются при перезаполнении)."""
        self.locked_cells = {}

    def transfer_num_to_str(self):
        '''Перевод данных в формат для таблицы (str)'''
        for i, item_i in enumerate(self.combo_values_list):
            for j, item_j in enumerate(item_i):
                self.combo_values_list[i][j] = str(item_j)


    def save_current_data(self):
        if self.ind_click == 0:
            return "break"

        if not self.row_id or self.row_id == '' or not self.col_id:
            return "break"

        if not self.exists(self.row_id):
            return "break"


        # Получаем числовой индекс колонки (из "#1" делаем 0, из "#2" делаем 1)
        # Это универсальный способ для self.set
        try:
            col_index = int(self.col_id.replace('#', '')) - 1
        except ValueError:
            return "break"

        abs_row_idx = self.index(self.row_id)

        if [abs_row_idx, col_index] in self.combobox_fields_list:
            val = self.ComboboxPopup.get()
            # Используем индекс колонки для записи
            self.set(self.row_id, col_index, val)
            self._notify_cell_saved(self.row_id, col_index, val)
        else:
            new_value = self.EntryPopup.get()
            if new_value == '':
                # пустая строка обычно игнорируется, но для колонок из
                # allow_empty_columns это штатный способ снять ограничение
                if col_index in self.allow_empty_columns:
                    self.set(self.row_id, col_index, '')
                    self._notify_cell_saved(self.row_id, col_index, '')
            else:
                try:
                    result = self.input_validation(new_value, col_index)
                    self.set(self.row_id, col_index, result)
                    self._notify_cell_saved(self.row_id, col_index, result)
                except ValueError:
                    mb.showerror('Ошибка', 'Неверное число в поле ввода!')
                    raise ValueError
        # except Exception as e:
        #     print(f"Save error: {e}")


    def _notify_cell_saved(self, row_id, col_index, value):
        """Сообщает внешнему коду, что ячейка отредактирована."""
        callback = getattr(self, 'on_cell_saved', None)
        if callable(callback):
            try:
                callback(row_id, col_index, value)
            except Exception as error:
                print('on_cell_saved:', error)

    def create_event_from_iid(self, row_id, col_id):
        bbox = self.bbox(row_id, col_id)

        if bbox:
            center_x = bbox[0] + bbox[2] // 2
            center_y = bbox[1] + bbox[3] // 2

            event = tk.Event()
            event.x = center_x
            event.y = center_y
            event.widget = self

            return event
        return None

    def _on_popup_focus_out(self, event=None):
        """
        Фокус ушёл из поля - сохраняем введённое и закрываем.

        Выпадающий список открывается отдельным окном и тоже забирает фокус,
        поэтому проверяем, не он ли его получил.
        """
        if not self.ind_click:
            return
        try:
            focused = self.focus_get()
        except Exception:
            focused = None
        if focused is not None:
            widget = focused
            while widget is not None:
                if widget in (self.EntryPopup, self.ComboboxPopup):
                    return
                widget = getattr(widget, 'master', None)
        try:
            self.save_current_data()
        except ValueError:
            pass
        self.cancel_popups()

    def cancel_popups(self):
        """Закрывает поле ввода, ничего не сохраняя."""
        try:
            self.EntryPopup.delete(0, tk.END)
            self.EntryPopup.place_forget()
            self.ComboboxPopup.place_forget()
        except Exception:
            pass
        self.ind_click = 0
        self._redraw_merges()

    def clear_popups(self):
        self.focus_force()
        self.EntryPopup.delete(0, tk.END)
        self.EntryPopup.place_forget()
        self.ComboboxPopup.place_forget()
        self.ind_click = 0
        self._redraw_merges()

    def get_click_info(self, event, type_event):


        if type_event:

            region_name = self.identify_region(event.x, event.y)
            if region_name == 'heading' or region_name == 'separator':
                return 'break'
            #
            rowid = self.identify_row(event.y)
            column = self.identify_column(event.x)

            if rowid == '' or self._is_locked(self._col_index(column), rowid):
                return 'break'

            row_values = self.item(rowid, 'values')
            # Если все значения в строке пустые или состоят из пробелов
            if not any(str(v).strip() for v in row_values):
                return 'break'

            # text = self.item(rowid, 'values')[int(column[1:])-1]
            absolute_row_index = self.index(rowid)
            absolute_col_index = self._col_index(column)
        else:
            try:
                self.save_current_data()
            except ValueError:
                self.row_id = self.focus()
                self.clear_popups()
                event1 = self.create_event_from_iid(self.row_id, self.col_id)
                if event1 is not None:
                    self.get_click_info(event1, 1)
                return "break"

        #
        # Примерный контур:
        # Получение данных из ячейки которая была выбрана, это или
        # комбо или энтри -> координаты ячейки (куда вставлять) содержимое, содержимое (текст)

        # В этой функции, при нажатии берем полученный координаты и значения и всталяем в предыдущюю ячейку,
        # получаем новые координаты и повторяем цикл

        # При этом надо предусмотреть выход из цикла по причинам: ошибка данных, подтверждение пользователем,
        # интеракция с другим объектом (не таблицой)
        #

        if not type_event:
            self.clear_popups()
            return

        self.ind_click = 1
        if [absolute_row_index, absolute_col_index] in self.combobox_fields_list:
            self.popup_combobox(rowid, column)
            self.some_popup = self.ComboboxPopup
        else:
            self.popup_entry(rowid, column)
            self.some_popup = self.EntryPopup


    def move_and_save(self, event):
        allowed_keys = ['Up', 'Down', 'Left', 'Right', 'Tab']

        if event.keysym == "Return":
            try:
                self.save_current_data()
                self.clear_popups()
            except ValueError:
                pass
            return "break"

        if event.keysym in allowed_keys:
            # Если внутри Entry, при движении влево/вправо сначала двигаем курсор по тексту
            entry_widget = getattr(self.EntryPopup, '_entry', None)
            if event.widget in (self.EntryPopup, entry_widget) and event.keysym in ('Left', 'Right'):
                text_value = self.EntryPopup.get()
                cursor_pos = self.EntryPopup.index(tk.INSERT)
                has_selection = self.EntryPopup.select_present()

                if has_selection:
                    self.EntryPopup.select_clear()
                    if event.keysym == 'Left':
                        self.EntryPopup.icursor(0)
                    else:
                        self.EntryPopup.icursor(len(text_value))
                    return "break"

                if event.keysym == 'Left' and cursor_pos > 0:
                    return None
                if event.keysym == 'Right' and cursor_pos < len(text_value):
                    return None
                # Если курсор на границе, продолжаем логику движения между ячейками

            try:
                self.save_current_data()
            except ValueError:
                self.row_id = self.focus()
                self.clear_popups()
                v_err_env = self.get_cell_center_event(self.row_id, self.col_id)
                if v_err_env:
                    self.after(10, lambda: self.get_click_info(v_err_env, 1))
                return "break"

            current_item = self.focus()
            if not current_item: return

            self.EntryPopup.place_forget()
            self.ComboboxPopup.place_forget()
            self.ind_click = 0

            col_idx = self._col_index(self.col_id)      # с нуля
            num_cols = len(self.cget("columns"))

            target_item = current_item
            target_col_idx = col_idx

            def is_separator(iid):
                if not iid: return False
                vals = self.item(iid, 'values')
                return not any(str(v).strip() for v in vals)

            if event.keysym == "Up":
                temp_item = self.prev(current_item)
                while temp_item and is_separator(temp_item):
                    temp_item = self.prev(temp_item)
                if temp_item:
                    target_item = temp_item
                else:
                    target_item = current_item

            elif event.keysym == "Down":
                temp_item = self.next(current_item)
                while temp_item and is_separator(temp_item):
                    temp_item = self.next(temp_item)
                if temp_item:
                    target_item = temp_item
                else:
                    target_item = current_item

            elif event.keysym == "Left":
                if col_idx > 0 and not self._is_locked(col_idx - 1, self.row_id):
                    target_col_idx = col_idx - 1

            elif event.keysym == "Right":
                if (col_idx < num_cols - 1
                        and not self._is_locked(col_idx + 1, self.row_id)):
                    target_col_idx = col_idx + 1

            elif event.keysym == "Tab":
                # Переход к следующей ячейке.
                next_col = col_idx + 1
                while next_col < num_cols and self._is_locked(next_col,
                                                              self.row_id):
                    next_col += 1

                if next_col < num_cols:
                    target_col_idx = next_col
                else:
                    # Если текущая строка закончилась, перейти на первую коло
                    temp_item = self.next(current_item)
                    while temp_item and is_separator(temp_item):
                        temp_item = self.next(temp_item)
                    if temp_item:
                        target_item = temp_item
                        target_col_idx = 0
                        while target_col_idx < num_cols and self._is_locked(target_col_idx):
                            target_col_idx += 1
                        if target_col_idx >= num_cols:
                            target_col_idx = col_idx
                    else:
                        target_col_idx = col_idx

            new_col_id = f"#{target_col_idx + 1}"
            self.col_id = new_col_id
            self.row_id = target_item

            self.selection_set(target_item)
            self.focus(target_item)
            self.see(target_item)

            def safe_popup_show(item, col, attempts=10):
                v_env = self.get_cell_center_event(item, col)
                if v_env:
                    self.get_click_info(v_env, 1)
                elif attempts > 0:
                    self.after(5, lambda: safe_popup_show(item, col, attempts - 1))

            self.after(5, lambda: safe_popup_show(target_item, new_col_id))

            return "break"




    def get_cell_center_event(self, item_id, col_id):
        bbox = self.bbox(item_id, col_id)

        if bbox:
            x, y, width, height = bbox
            center_x = x + (width // 2)
            center_y = y + (height // 2)

            class VirtualEvent:
                def __init__(self, x, y) -> None:
                    self.x = x
                    self.y = y

            return VirtualEvent(center_x, center_y)
        return None



    def change_row_event(self, event):
        pass


    def input_validation(self, my_input, col_index=None):
        '''
        Проверка введённого значения. Для столбцов из text_columns текст
        принимается как есть, для остальных значение обязано быть числом.
        '''
        if col_index is not None and col_index in self.text_columns:
            return str(my_input).strip()

        normalized_input = str(my_input).replace(',', '.')

        # ^ - начало строки
        # [-+]? - необязательно плбс или минус
        # \d+ - одна или более цифр
        # (\.\d+)? - необязательная дробная часть
        # $ - конец строки

        pattern = r'^[-+]?\d+(\.\d+)?$'
        # pattern = r'^\d+(\.\d+)?$' # Положительные числа  0
        # pattern = r'(?!0+(\.0+)?$)\d+(\.\d+)?$' # Положительные числа без 0
        # pattern = r'^[-+]?\d+$' # Только целые числа

        if re.match(pattern, normalized_input):
            value = float(normalized_input)
            if value.is_integer():
                return int(value)
            else:
                return round(value, 5)
        else:
            raise ValueError



    def popup_combobox(self, rowid, column):

        self.update_idletasks()

        bbox = self.bbox(rowid, column)
        if not bbox:
            # строка вне видимой области - редактор показывать не на чем
            return "break"
        x, y, width, height = bbox
        pady = height // 2
        #

        self.ComboboxPopup.place_forget()
        self.EntryPopup.place_forget()

        abs_row_ind = self.index(rowid)
        abs_col_ind = self._col_index(column)

        # Текущая пара координат ячейки
        current_cell = [abs_row_ind, abs_col_ind]

        if current_cell not in self.combobox_fields_list:
            return "break"

        # список значений мог быть присвоен извне уже после __init__
        self.transfer_num_to_str()

        # Ищем индекс пары [строка, столбец] в списке разрешенных комбобоксов
        transf_ind = self.combobox_fields_list.index(current_cell)
        if transf_ind >= len(self.combo_values_list):
            return "break"

        self.ComboboxPopup.configure(values=self.combo_values_list[transf_ind])

        text = self.set(rowid, column)

        self.ComboboxPopup.set(str(text))

        self.ComboboxPopup.configure(width=width,
                                  height=height)
        self.ComboboxPopup.place(x=x, y=y+pady, anchor=tk.W)
        self.ComboboxPopup.lift()

        self.after(5, lambda: self.ComboboxPopup.focus())
        #
        self.row_id, self.col_id = rowid, column

    def _convert_to_number(self, value):
        val_str = str(value).strip()
        try:
            return int(val_str)
        except ValueError:
            try:
                return float(val_str)
            except ValueError:
                return value

    def get_data(self):
        # закрываем открытый редактор; если в нём мусор, save_current_data
        # бросает ValueError - чтение таблицы из-за этого падать не должно
        try:
            self.get_click_info(None, 0)
        except ValueError:
            self.clear_popups()
        all_data = []
        all_it_ids = self.get_children()
        for i in all_it_ids:
            item_details = self.item(i)
            raw_values = item_details['values']
            #
            converted_values = []
            for val in raw_values:
                converted_values.append(self._convert_to_number(val))
            all_data.append(converted_values)
        return all_data



    def on_choose(self, event):
        self.ComboboxPopup.focus_set()
        # self.get_click_info(event, 0)




    def popup_entry(self, rowid, column):
        '''Вызов виджета и его расположение в таблице.'''
        self.update_idletasks()

        # у объединённой ячейки поле раскрывается на весь диапазон
        bbox = self._merge_span_bbox(rowid) or self.bbox(rowid, column)
        if not bbox:
            return "break"
        x, y, width, height = bbox
        pady = height // 2
        # pady = 0 # NW
        #
        text = self.item(rowid, 'values')[self._col_index(column)]
        # col_id = self.column(column, 'id') # Получаем индекс или имя
        # text = self.set(rowid, column) # Самый надежный способ взять текст из ячейки
        #
        self.ComboboxPopup.place_forget()
        self.EntryPopup.place_forget()
        #
        self.EntryPopup.delete(0, tk.END)
        self.EntryPopup.insert(0, text)


        self.EntryPopup.configure(width=width,
                                  height=height)
        self.EntryPopup.place(x=x, y=y+pady, anchor=tk.W)

        # накладка объединённой ячейки создаётся позже поля ввода и потому
        # оказывается ВЫШЕ него: поле открывалось, но его не было видно
        label = self._merge_labels.get(rowid)
        if label is not None:
            label.place_forget()
        self.EntryPopup.lift()

        self.EntryPopup['exportselection'] = False
        self.EntryPopup.icursor(tk.END)
        self.EntryPopup.select_clear()
        self.after(10, lambda: self.EntryPopup.focus())
        #
        self.row_id, self.col_id = rowid, column

    def round_to_next_even_num(self, num):
        num = math.ceil(num)
        return num + (num % 2)

    def set_style(self, fonts_size):
        '''Размер шрифта осн., размер шрифта заголовка, высота столбца'''
        # базовые (проектные) размеры запоминаем один раз - их использует
        # ResponsiveScaler при масштабировании интерфейса
        if not hasattr(self, '_base_fonts_size'):
            self._base_fonts_size = list(fonts_size)

        s = ttk.Style()
        '''Стили для таблиц ТК.'''
        s.theme_use('clam')
        #
        # Собственное имя стиля у каждой таблицы: иначе последний вызов
        # set_style переписывал размеры сразу всем таблицам приложения.
        # Оформление при этом не меняется - настройки те же самые.
        if not hasattr(self, 'name'):
            self.name = "Custom_popup_editable%d.Treeview" % id(self)
        if customtkinter.CTk._get_appearance_mode(self.master) == 'dark':
            s.configure(self.name, highlightthickness=0, bd=1, foreground='white',
                            font=('Recoleta', -fonts_size[0]),
                            background=ui.AdditionalFunctions.get_add_color(self.master),
                            fieldbackground="gray17")
        else:
            s.configure(self.name, highlightthickness=0, bd=0, foreground='black',
                            font=('Recoleta', -fonts_size[0]), background=ui.AdditionalFunctions.get_add_color(self.master))
        s.configure(self.name+".Heading",
                        font=('Recoleta', -fonts_size[1], 'bold'),
                        background="lightsteelblue",
                        relief="flat")
        s.configure(self.name, rowheight=fonts_size[2])#self.round_to_next_even_num(fonts_size[0]*1.6))
        s.layout(self.name, [(self.name+'.treearea', {'sticky': 'nswe'})])
        s.map(self.name, background=[('selected', 'dimgray')])

        self.EntryPopup.configure(font=("Recoleta", -fonts_size[0]))
        self.ComboboxPopup.configure(button_color=ui.AdditionalFunctions.get_main_color(self.master),
            fg_color=ui.AdditionalFunctions.get_main_color(self.master),
            corner_radius=32,
            font=("Recoleta", -fonts_size[0]),
            dropdown_font=("Recoleta", -fonts_size[0]),
            state='readonly',
            anchor='center')
        self.ComboboxPopup['exportselection'] = True
        self.ComboboxPopup._bg_color=ui.AdditionalFunctions.get_main_color(self.master)

        self.configure(style=self.name)

        self.combo_font = font.Font(family="Recoleta", size=-fonts_size[0])

    def set_headings_size(self, headings: list, width: list):
        if not hasattr(self, '_base_widths'):
            self._base_headings = list(headings)
            self._base_widths = list(width)

        for i, heading in enumerate(headings):
            self.heading(heading, text=heading)
            self.column(heading, width = width[i], anchor=tk.CENTER)

    # def on_destroy(self, event):
    #     # if self.old_vals[0] != 'Шаг вывода значений':
    #     self.tv.unbind('<MouseWheel>')
    #     self.tv.unbind('<Button-4>')
    #     self.tv.unbind('<Button-5>')
    #     self.destroy()


    def set_scrollbar(self, scrollbar):
        self.vbar = scrollbar


    def custom_scroll(self, *args):
        if hasattr(self, 'vbar'):
            self.vbar.set(*args)

        if self.row_id != -1 and self.ind_click:
            bbox = self.bbox(self.row_id, self.col_id)

            if bbox:
                x, y, w, h = bbox
                self.some_popup.configure(width=w,
                                        height=h)
                self.some_popup.place(x=x, y=y + h // 2, anchor=tk.W)
            else:
                self.some_popup.place_forget()

        self._redraw_merges()


if __name__ == "__main__":

    def test_foo():
        for item in table.get_children():
            table.delete(item)

        for i1 in test_arr:
            aaa = []
            for j1 in i1:
                j1 = str(j1) + f'.{np.random.randint(1, 100)}'
                aaa.append(j1)
            table.insert('', tk.END, values=aaa)





    test_arr = [['apple', 11, 32],
                ['banana', 23, 41],
                ['', '', ''],
                ['ananas', 42, 20],
                ['blueberry', 86, 22],
                ['', '', ''],
                ['rasberry', 32, 21],
                ['', '', ''],
                ['', '', ''],
                ]

    customtkinter.set_appearance_mode("System")  # "System", "Light", "Dark"
    customtkinter.set_default_color_theme("dark-blue") # "blue", "green", "dark-blue"

    # Создание главного окна
    app = customtkinter.CTk()
    app.geometry("1800x900")
    app.title("Мое окно на CustomTkinter")
    app.call('tk', 'scaling', 1.33) # почему-то 33%, так становятся крупнее значки матплотлиба toolbar
    # #
    customtkinter.deactivate_automatic_dpi_awareness()
    # Функция для кнопки


    headings = ['Параметр', 'Значение', 'Хар-ка']

    ind_combo = [[0, 1],
                 [2, 1],
                 [1, 2],
                 [3, 2]] # [строка, столбец], нумерация с нуля
    cmbo_val = [[45, "another banana", 85],
                [0.1, 0.4, 2.4],
                ['a', 'b', 'c'],
                ['d', 'e', 'f']]

    table = EditableTabel(master=app,
                          combobox_fields_list=ind_combo,
                          combo_values_list=cmbo_val,
                          cols_not_to_modify=[0],
                          columns=headings, show='headings', selectmode='browse')
    table.config(height=3)
    table.place(x=500, y=200)
    table.set_style([22, 20, 36])
    table.set_headings_size(headings, [300, 160, 140])


    for i1 in test_arr:
        table.insert('', tk.END, values=i1)



    ctk_scrollbar = customtkinter.CTkScrollbar(app,
                                                command=table.yview,
                                                height=150)
    table.set_scrollbar(ctk_scrollbar)
    ctk_scrollbar.place(x=1105, y=200)

    btw = customtkinter.CTkButton(app, command=table.get_data)
    btw1 = customtkinter.CTkButton(app, command=test_foo)
    btw.place(relx=0.7, rely=0.7)
    btw1.place(relx=0.7, rely=0.75)


    # Запуск цикла

    app.mainloop()


