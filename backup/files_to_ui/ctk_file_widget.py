import os
import customtkinter as ctk
import tkinter as tk
from tkinter import ttk
from files_to_ui import add_functions_to_ui as ui
from paths import app_path

class CTkFileWidget(ctk.CTkFrame):
    def __init__(
        self,
        master,
        width=500,
        height=400,
        hidden_files=False,
        initialdir=".",
        save=False,
        save_extension="",
        file_extentions=None,
        open_folder=False,
        command=None,
        button_color=None,
        btn_hover_color=None,
        button_radius=None,
        button_hover=True,
        button_border=None,
        btn_border_color=None,
        btn_text_color=None,
        ok_text="OK",
    ):
        super().__init__(master, width=width, height=height)
        self.pack_propagate(False)

        self.hidden_files = hidden_files
        self.save_mode = save
        self.save_extension = save_extension
        self.file_extentions = file_extentions
        self.open_folder = open_folder
        self.command = command

        self.path = None

        # Images by Vijay Verma from Wikimedia Commons, licensed under CC0 1.0
        self.folder_image = tk.PhotoImage(file=app_path('app_data', 'icons', 'folder.png'))
        self.file_image = tk.PhotoImage(file=app_path('app_data', 'icons', 'file.png'))

        self.path_frame = ctk.CTkFrame(self)
        self.path_frame.pack(fill=ctk.X, padx=10, pady=10)

        absolute_path = os.path.abspath(initialdir)
        self.initialdir = ctk.StringVar(value=absolute_path)

        self.path_entry = ctk.CTkEntry(self.path_frame, textvariable=self.initialdir)
        self.path_entry.pack(expand=True, fill=ctk.X, side=ctk.LEFT, padx=10, pady=10)
        self.path_entry.bind("<Return>", self._populate_file_list)

        btn_frame = ctk.CTkFrame(self, fg_color=ui.AdditionalFunctions.get_add_color(self))
        btn_frame.pack(side=ctk.BOTTOM, fill=ctk.X, padx=10, pady=10)

        self.up_btn = ctk.CTkButton(
            btn_frame, text="↑", width=30, command=self._up
        )
        self.up_btn.pack(side=tk.RIGHT, fill=ctk.X, padx=(10, 1), pady=10)

        if save_extension:
            extension_btn = ctk.CTkButton(
                self.path_frame, text=save_extension, width=50, hover=False
            )
            extension_btn.pack(side=ctk.RIGHT, padx=10, pady=10)

        buttons = [self.up_btn]

        self.selected_file_entry = ctk.CTkEntry(btn_frame,
                                                placeholder_text='Файл не выбран')
        self.selected_file_entry.pack(side=ctk.LEFT, fill=ctk.X,
                                      expand=True, padx=1, pady=10)
        self.selected_file_entry.configure(state='readonly')

        for button in buttons:
            button.configure(hover=button_hover)

            if button_color is not None:
                button.configure(fg_color=button_color)
            if btn_hover_color is not None:
                button.configure(hover_color=btn_hover_color)
            if button_radius is not None:
                button.configure(corner_radius=button_radius)
            if button_border is not None:
                button.configure(border_width=button_border)
            if btn_border_color is not None:
                button.configure(border_color=btn_border_color)
            if btn_text_color is not None:
                button.configure(text_color=btn_text_color)


        if self.save_mode:
            self.save_entry = ctk.CTkEntry(
                self, placeholder_text="Enter name for save..."
            )
            self.save_entry.pack(side=ctk.BOTTOM, fill=ctk.X, padx=10)

        self.tree_frame = ctk.CTkFrame(self)
        self.tree_frame.pack(fill=ctk.BOTH, expand=True, padx=10, pady=5)

        # Собственное имя стиля: "Treeview" - общий стиль всего приложения,
        # и правка размеров здесь задевала бы чужие таблицы.
        self.style_name = "FileWidget%d.Treeview" % id(self)
        self._base_font_size = 14      # проектный размер, от него и масштаб
        self._base_row_height = 32
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(self.style_name, rowheight=self._base_row_height)

        if ctk.get_appearance_mode() == "Dark":
            style.configure(
                self.style_name,
                background="gray17",
                fieldbackground="gray17",
                foreground="#DCE4EE",
            )
        style.layout(self.style_name,
                     [(self.style_name + '.treearea', {'sticky': 'nswe'})])

        self.tree = ttk.Treeview(self.tree_frame, show="tree",
                                 style=self.style_name)
        self.tree.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.tree.tag_configure('selected_file', background='#2D5A27', foreground='white') 
        
        self.tree.bind("<<TreeviewSelect>>", self._on_single_click)
        self.tree.bind("<Double-1>", self._on_double_click)

        self.set_font_scale(1.0)
        self.after(10, self._populate_file_list) # Даем Tkinter 10мс на прогрузку переменных
        self._scroll_entry_to_end()

    def set_font_scale(self, scale):
        """
        Масштабирует текст виджета. Список файлов - это ttk.Treeview, размеры
        у него задаются стилем, а поля ввода и кнопка - обычные CTk-виджеты.
        """
        size = max(9, int(round(self._base_font_size * scale)))
        row = max(18, int(round(self._base_row_height * scale)))

        style = ttk.Style()
        style.configure(self.style_name, font=('Recoleta', -size), rowheight=row)

        for widget in (self.path_entry, self.selected_file_entry,
                       getattr(self, 'save_entry', None), self.up_btn):
            if widget is None:
                continue
            try:
                widget.configure(font=('Recoleta', -size))
            except Exception:
                pass


    def _populate_file_list(self, event=None):
        # Получаем текст из Entry (чистое имя без расширения)
        current_entry_text = self.selected_file_entry.get().strip()
        
        for item in self.tree.get_children():
            self.tree.delete(item)
            
        try:
            target_dir = os.path.normpath(self.initialdir.get())
            if not os.path.isdir(target_dir):
                return
            
            items = sorted(os.listdir(target_dir))
            for item in items:
                if item.startswith(".") and not self.hidden_files:
                    continue
                
                full_path = os.path.join(target_dir, item)
                is_dir = os.path.isdir(full_path)
                
                # Фильтр расширений
                if not is_dir and self.file_extentions:
                    if not any(item.lower().endswith(ext.lower()) for ext in self.file_extentions):
                        continue

                node_id = self.tree.insert("", tk.END, text=f" {item}", 
                                          image=self.folder_image if is_dir else self.file_image)
                
                # ПРОВЕРКА ДЛЯ ПОДСВЕТКИ:
                if not is_dir:
                    # Сравниваем имя файла без расширения с текстом в Entry
                    name_no_ext = os.path.splitext(item)[0]
                    if name_no_ext == current_entry_text and current_entry_text != "":
                        self.tree.item(node_id, tags=('selected_file',))
                        self.tree.see(node_id)
                        self.tree.selection_set(node_id)
                    
        except Exception as e:
            print(f"Ошибка при заполнении списка: {e}")

    def _on_double_click(self, event=None):
        selection = self.tree.selection()
        if not selection:
            return
        
        item_id = selection[0]
        name = self.tree.item(item_id, "text").strip()
        full_path = os.path.join(self.initialdir.get(), name)

        if os.path.isfile(full_path):
            # Извлекаем путь и имя БЕЗ расширения
            path_without_ext = os.path.splitext(full_path)[0]
            name_without_ext = os.path.splitext(name)[0]
            
            # 1. Записываем в Entry только имя (без .par, .py и т.д.)
            self.selected_file_entry.configure(state='normal')
            self.selected_file_entry.delete(0, tk.END)
            self.selected_file_entry.insert(0, name_without_ext)
            self.selected_file_name = name_without_ext
            
            if not self.save_mode:
                self.selected_file_entry.configure(state='readonly')
            
            # 2. Обновляем визуальную подсветку (зеленый фон)
            for child in self.tree.get_children():
                self.tree.item(child, tags=())
            self.tree.item(item_id, tags=('selected_file',))
            
            # 3. Сохраняем итоговый путь БЕЗ расширения
            self.path = path_without_ext
            
            # 4. Вызываем внешнюю команду
            if self.command:
                try:
                    self.command() # Если функция не принимает аргументов
                except TypeError:
                    self.command(self.path) # Если принимает путь

    def _ok_action(self):
        # Берем имя из поля (оно там уже без расширения после клика)
        filename = self.selected_file_entry.get().strip()
        if not filename:
            return
            
        # Формируем итоговый путь без добавления расширений
        self.path = os.path.join(self.initialdir.get(), filename)
        
        if self.command:
            try:
                self.command()
            except TypeError:
                self.command(self.path)


    def _on_single_click(self, event=None):
        selection = self.tree.selection()
        if not selection: return
        
        item_id = selection[0]
        # ВАЖНО: .strip() убирает тот самый пробел, который мы добавили для красоты перед иконкой
        name = self.tree.item(item_id, "text").strip()
        full_path = os.path.join(self.initialdir.get(), name)

        if os.path.isdir(full_path):
            self.initialdir.set(os.path.abspath(full_path))
            self._populate_file_list()
            self._scroll_entry_to_end()


    def _up(self):
        current = os.path.normpath(self.initialdir.get())
        parent = os.path.dirname(current)
        if current != parent:
            self.initialdir.set(parent)
            self._populate_file_list()
            self._scroll_entry_to_end()

    def _scroll_entry_to_end(self):
        self.path_entry.xview_moveto(1.0)



if __name__ == '__main__':
    root = ctk.CTk()
    root.geometry("650x550")
    filewidget = CTkFileWidget(root, command=lambda: print(f"Path selected: {filewidget.path}"))
    filewidget.pack(padx=20, pady=20, fill="both", expand=True)
    root.mainloop()
