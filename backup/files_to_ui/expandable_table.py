import customtkinter
import tkinter as tk
from tkinter import ttk, messagebox as mb
import re
import math
try:
    from files_to_ui import add_functions_to_ui as ui
except ModuleNotFoundError:
    import add_functions_to_ui as ui


class DynamicEditableTable(ttk.Treeview):
    def __init__(self, master, headings, widths, show_index=True, **kw):
        self.show_index = show_index
        self.display_headings = (["№"] + headings) if show_index else headings
        self.display_widths = ([60] + widths) if show_index else widths
        
        super().__init__(master, columns=self.display_headings, show='headings', **kw)
        
        self.cols_not_to_modify = ["#1"] if show_index else []
        self.row_id = ""
        self.col_id = ""
        self.ind_click = 0
        self.vbar = None 
        
        # Виджет ввода
        self.EntryPopup = customtkinter.CTkEntry(self, border_width=0, corner_radius=0, justify='center')
        self.EntryPopup.bind('<Return>', self.handle_enter)
        self.EntryPopup.bind('<Tab>', self.handle_enter)
        self.EntryPopup.bind('<Key>', self.move_and_save)
        
        # Привязываем синхронизацию позиции
        self.configure(yscrollcommand=self.sync_scroll)
        
        self.bind('<Button-1>', lambda e: self.get_click_info(e, 0))
        self.bind('<Double-Button-1>', lambda e: self.get_click_info(e, 1))
        self.bind('<Delete>', self.delete_current_row)
        
        # БИНДИНГИ Ctrl+I (на таблицу и на Entry)
        self.bind('<Control-i>', self.insert_row_above)
        self.bind('<Control-I>', self.insert_row_above)
        self.EntryPopup.bind('<Control-i>', self.insert_row_above)
        self.EntryPopup.bind('<Control-I>', self.insert_row_above)
        #
        self.setup_columns()
        self.init_initial_rows()
        self.set_style(17)

    def setup_columns(self):
        for h, w in zip(self.display_headings, self.display_widths):
            self.heading(h, text=h)
            self.column(h, width=w, anchor=tk.CENTER)

    def set_scrollbar(self, scrollbar):
        self.vbar = scrollbar
        self.vbar.configure(command=self.yview)
        self.configure(yscrollcommand=self.sync_scroll)

    def sync_scroll(self, *args):
        if self.vbar: self.vbar.set(*args)
        if self.ind_click and self.row_id:
            bbox = self.bbox(self.row_id, self.col_id)
            tree_height = self.winfo_height()
            if bbox:
                x, y, w, h = bbox
                if y < 0 or (y + h) > tree_height:
                    self.EntryPopup.place_forget()
                else:
                    self.EntryPopup.configure(width=w+1, height=h)
                    self.EntryPopup.place(x=x, y=y + h // 2, anchor=tk.W)
            else:
                self.EntryPopup.place_forget()

    def init_initial_rows(self):
        self.add_new_row() 
        self.add_new_row() 
        self.update_row_states()

    def add_new_row(self, index=tk.END):
        values = [""] * len(self.display_headings)
        new_item = self.insert('', index, values=values)
        self.reindex()
        return new_item

    def insert_row_above(self, event=None):
        """Вставка строки над выделенной с сохранением активной колонки."""
        selection = self.selection()
        if not selection:
            return "break"
        
        target_item = selection[0]

        # 1. Запоминаем текущую колонку, если поле было открыто
        saved_col = self.col_id if self.ind_click and self.col_id else None

        # 2. Сохраняем данные и закрываем старый popup
        if self.ind_click:
            try:
                self.save_current_data()
            except ValueError:
                return "break"
            self.clear_popups()

        # 3. Вычисляем индекс и вставляем новую строку
        current_pos = self.index(target_item)
        new_row = self.add_new_row(current_pos)
        
        # 4. Фокусируемся на новой строке
        self.selection_set(new_row)
        self.focus(new_row)
        self.see(new_row)
        
        # 5. Определяем целевую колонку: 
        # Если была активна колонка - используем её, иначе первую доступную
        if saved_col:
            target_col = saved_col
        else:
            target_col = "#2" if self.show_index else "#1"
        
        # 6. Устанавливаем координаты для нового popup
        self.row_id = new_row
        self.col_id = target_col
        
        self.auto_manage_rows()
        # 7. Открываем ввод в той же вертикали (колонке)
        self.after(10, self.popup_entry) 
        
        return "break"


    def is_row_empty(self, item_id):
        if not item_id or not self.exists(item_id): return True
        values = self.item(item_id, 'values')
        if not values: return True
        start_idx = 1 if self.show_index else 0
        return all(str(v).strip() in ("", "None") for v in values[start_idx:])

    def reindex(self):
        if self.show_index:
            for i, item in enumerate(self.get_children()):
                vals = list(self.item(item, 'values'))
                if vals:
                    vals[0] = str(i + 1)
                    self.item(item, values=vals)

    def auto_manage_rows(self):
        items = list(self.get_children())
        if not items: return
        for item in items[:-2]:
            if self.is_row_empty(item) and item != self.row_id:
                self.delete(item)
        items = list(self.get_children())
        if not items or not self.is_row_empty(items[-1]):
            self.add_new_row()
        while len(self.get_children()) < 2:
            self.add_new_row()
        self.reindex()
        self.update_row_states()
        self.update()

    def update_row_states(self):
        items = self.get_children()
        last_data_idx = -1
        for i, item in enumerate(items):
            if not self.is_row_empty(item):
                last_data_idx = i
        allowed_limit = last_data_idx + 1
        for i, item in enumerate(items):
            tags = ['even' if i % 2 == 0 else 'odd']
            if item == self.row_id and self.ind_click:
                tags.append('active_row')
            tags.append('enabled' if i <= allowed_limit else 'locked')
            self.item(item, tags=tags)

    def round_to_next_even_num(self, num):
        num = math.ceil(num)
        return num + (num % 2)

    def set_style(self, font_size):
        s = ttk.Style()
        s.theme_use('clam')
        bg_add = ui.AdditionalFunctions.get_add_color(self.master)
        bg_main = ui.AdditionalFunctions.get_main_color(self.master)
        self.name = "Custom_popup_expandable.Treeview"
        s.configure(self.name, highlightthickness=0, bd=0, foreground="white",
                        font=('Arial', -font_size), background=bg_add)
        s.configure(self.name+".Heading", font=('Arial', -font_size, 'bold'),
                        background="lightsteelblue", relief="flat") 
        s.configure(self.name, rowheight=self.round_to_next_even_num(font_size*1.5)) 
        s.layout(self.name, [(self.name+'.treearea', {'sticky': 'nswe'})]) 
        s.map(self.name, background=[('selected', 'dimgray')])
        self.tag_configure('even', background=bg_main)
        self.tag_configure('odd', background=bg_add)
        self.tag_configure('active_row', background='dimgray', foreground="white")
        self.tag_configure('locked', foreground="#666666")
        self.configure(style=self.name)
        self.EntryPopup.configure(font=("Arial", -font_size))

    def input_validation(self, my_input):
        normalized = str(my_input).replace(',', '.')
        if normalized.strip() == "": return ""
        if re.match(r'^[-+]?\d+(\.\d+)?$', normalized):
            val = float(normalized)
            return str(int(val)) if val.is_integer() else str(round(val, 5))
        raise ValueError

    def handle_enter(self, event=None):
        if not self.ind_click: return "break"
        try:
            self.save_current_data()
            self.row_id = "" 
            self.clear_popups()
            self.auto_manage_rows()
            self.focus_set()
        except ValueError: pass
        return "break"

    def get_click_info(self, event, type_event):
        region = self.identify_region(event.x, event.y)
        if self.ind_click: self.handle_enter()
        if region != 'cell': return
        rowid = self.identify_row(event.y)
        column = self.identify_column(event.x)
        if not rowid or 'locked' in self.item(rowid, 'tags') or column in self.cols_not_to_modify:
            return "break"
        self.row_id, self.col_id = rowid, column
        self.update_row_states()
        self.after(1, self.popup_entry)

    def popup_entry(self):
        if not self.row_id or not self.exists(self.row_id): return
        bbox = self.bbox(self.row_id, self.col_id)
        if not bbox: return
        x, y, w, h = bbox
        text = self.set(self.row_id, self.col_id)
        self.EntryPopup.delete(0, tk.END)
        self.EntryPopup.insert(0, text)
        self.EntryPopup.configure(width=w+1, height=h)
        self.EntryPopup.place(x=x, y=y + h//2, anchor=tk.W)
        self.ind_click = 1
        self.EntryPopup.focus_set()
        self.EntryPopup.select_range(0, tk.END)

    def save_current_data(self):
        if not self.ind_click or not self.row_id or not self.exists(self.row_id): return
        raw = self.EntryPopup.get()
        val = self.input_validation(raw)
        self.set(self.row_id, self.col_id, val)

    def move_and_save(self, event):
        if event.keysym == "Delete":
            self.clear_popups(); self.delete_current_row()
            return "break"
        if event.keysym in ("Return", "Tab"): 
            return self.handle_enter(event)
        if event.keysym not in ["Up", "Down", "Left", "Right"]: 
            return
        try:
            self.save_current_data()
            items_before = list(self.get_children())
            current_idx = items_before.index(self.row_id)
            row_was_deleted = False
            if self.is_row_empty(self.row_id) and current_idx < len(items_before) - 1:
                self.delete(self.row_id); row_was_deleted = True
            
            self.row_id = "" 
            self.auto_manage_rows()
            items_after = list(self.get_children())
            
            if row_was_deleted:
                new_r_idx = min(len(items_after) - 1, current_idx) if event.keysym == "Down" else max(0, current_idx - 1)
            else:
                if event.keysym == "Up": new_r_idx = max(0, current_idx - 1)
                elif event.keysym == "Down": new_r_idx = min(len(items_after) - 1, current_idx + 1)
                else: new_r_idx = current_idx
            
            cur_c_idx = int(self.col_id.replace('#', ''))
            new_c_idx = cur_c_idx
            if event.keysym == "Left": new_c_idx = max(2 if self.show_index else 1, cur_c_idx - 1)
            elif event.keysym == "Right": new_c_idx = min(len(self.display_headings), cur_c_idx + 1)
            
            self.row_id, self.col_id = items_after[new_r_idx], f"#{new_c_idx}"
            self.selection_set(self.row_id); self.see(self.row_id)
            self.update_row_states()
            self.after(1, self.popup_entry)
            return "break"
        except (ValueError, IndexError): return "break"

    def delete_current_row(self, event=None):
        sel = self.selection()
        if not sel: return
        if self.row_id in sel: self.clear_popups()
        for i in sel:
            if len(self.get_children()) > 1: self.delete(i)
        self.row_id = ""
        self.auto_manage_rows(); self.focus_set()

    def clear_popups(self):
        self.EntryPopup.place_forget()
        self.ind_click = 0; self.row_id = ""

    def _convert_to_number(self, value):
        val_str = str(value).strip()
        try:
            return int(val_str)
        except ValueError:
            try:
                return float(val_str)
            except ValueError:
                return value

    def get_data(self, indexing=False):
        self.handle_enter(None)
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

        new_all_data = [i[1:] for i in all_data]
        cleaned_data = [item for item in new_all_data if all(str(x).strip() != '' for x in item)]

        if indexing:
            for i, item in enumerate(cleaned_data):
                item.insert(i+1, 0)
        return cleaned_data



# Тестовый запуск
if __name__ == "__main__":
    app = customtkinter.CTk()
    app.geometry("800x500")
    app.call('tk', 'scaling', 1.33) # почему-то 33%, так становятся крупнее значки матплотлиба toolbar
    # #
    customtkinter.deactivate_automatic_dpi_awareness() 

    # Эмуляция ваших функций
    class AF:
        @staticmethod
        def get_main_color(m): return "#2b2b2b"
        @staticmethod
        def get_add_color(m): return "#333333"
    
    # Замена для теста, если нет вашего файла add_functions_to_ui
    AdditionalFunctions = AF 
    
    # Создаем таблицу
    table = DynamicEditableTable(app, headings=["Параметр", "Значение"], widths=[200, 100])
    table.config(height=4)
    table.pack(side="left", fill="both", expand=True)

    # Создаем скроллбар
    scrollbar = customtkinter.CTkScrollbar(app)
    scrollbar.pack(side="right", fill="y")

    # Связываем их
    table.set_scrollbar(scrollbar)

    btw1 = customtkinter.CTkButton(app, command=table.get_data)
    btw1.pack()

    app.mainloop()
