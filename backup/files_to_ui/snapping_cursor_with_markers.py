import numpy as np
import customtkinter
import tkinter as tk
import matplotlib.pyplot as plt
from scipy import interpolate
from matplotlib.colors import LinearSegmentedColormap


class SnappingCursorWithMarkers:
    """
    Продвинутый курсор с поддержкой множественных отметок с цветовой градацией.
    
    Особенности:
    - Множественные отметки (ограничиваются max_markers)
    - Цветовая градация от красного (первая) к зеленому (последняя)
    - Маркеры всегда нумеруются от 1 до max_markers
    - При добавлении нового при лимите: удаляется #1, остальные сдвигаются, новый становится #max_markers
    - Создание диапазонов (две отметки)
    - Удаление последней отметки по Backspace
    - Очистка всех отметок
    """

    def __init__(self, master: customtkinter.CTkFrame,
                ax: plt,
                fg: plt,
                str_var_plot: tk.StringVar,
                line: plt,
                time_array: np.ndarray = None,
                max_markers: int = 5,
                snap_mode: str = "nearest",
                on_marker_added=None,
                on_markers_changed=None,
                toolbar=None,
                ignore_toolbar_modes=None,
                markers_enabled: bool = True):
        '''
        Инициализация курсора с поддержкой множественных отметок.
        
        Args:
            master: CTkFrame контейнер
            ax: matplotlib axes
            str_var_plot: StringVar для отображения координат
            line: линия графика
            time_array: массив времени (опционально)
            max_markers: максимальное количество отметок (по умолчанию 5)
            snap_mode: режим притяжения - "nearest" (к ближайшей точке) или "on_x" (только по оси X)
            on_marker_added: callback при добавлении отметки (x, y, index, marker_num)
            on_markers_changed: callback при изменении списка отметок (markers_list)
            toolbar: объект матплотлиб toolbar для отключения курсора при активном режиме
            ignore_toolbar_modes: режимы toolbar, при которых курсор отключен
        '''
        self.master = master
        self.color_curse = self._get_text_theme_color(master)
        
        self.ax = ax
        self.fg = fg
        self.line = line
        self.str_var_plot = str_var_plot
        self.time_array = time_array
        self.max_markers = max_markers
        self.snap_mode = snap_mode  # "nearest" или "on_x"
        self.on_marker_added = on_marker_added
        self.on_markers_changed = on_markers_changed
        self.toolbar = toolbar
        default_ignore = ('zoom rect', 'pan', 'pan/zoom', 'zoom')
        self.ignore_toolbar_modes = tuple(ignore_toolbar_modes) if ignore_toolbar_modes is not None else default_ignore
        self.markers_enabled = markers_enabled
        
        self._last_index = None
        
        # Флаг для автофокуса при наведении мыши
        self.is_focused = False
        
        # Список для хранения отметок
        self.markers = []  # [{'index': idx, 'x': x, 'y': y, 't': t, 'line': line, 'text': text}, ...]
        
        # Предзагруженные цвета для отметок (от красного к зеленому)
        self.marker_colors = self._generate_color_gradient()
        
        # Линии для обычного курсора (при наведении)
        self.horizontal_line = None
        self.vertical_line = None
        
        # Подключение к событиям клавиатуры
        self.canvas = ax.figure.canvas
        self.cid_key = self.canvas.mpl_connect('key_press_event', self.on_key_press)

        # Блиттинг: фон фигуры кэшируется, при движении мыши перерисовывается
        # только перекрестие, а не весь график целиком.
        self._background = None
        self._creating_background = False
        self.cid_draw = self.canvas.mpl_connect('draw_event', self._on_draw)

    @staticmethod
    def _get_text_theme_color(myself):
        '''Получить цвет текста в зависимости от темы.'''
        # Если master не передан или не является CTkFrame, используем белый по умолчанию
        if myself is None or not isinstance(myself, customtkinter.CTkFrame):
            return 'white'
        
        try:
            if customtkinter.CTkFrame._get_appearance_mode(myself) == 'light':
                return 'k'
            else:
                return 'white'
        except (AttributeError, TypeError):
            return 'white'

    def _generate_color_gradient(self):
        """Генерировать цветовую градацию от красного к зеленому"""
        colors = []
        for i in range(self.max_markers):
            # Интерполяция от красного (1, 0, 0) к зеленому (0, 1, 0)
            ratio = i / max(1, self.max_markers - 1)
            r = 1 - ratio
            g = ratio
            b = 0
            colors.append((r, g, b))
        return colors

    def set_init_data_to_sc(self):
        '''Получение данных с линии, вызывается 1 раз, при использовании курсоров.'''
        if hasattr(self.line, 'full_x') and hasattr(self.line, 'full_y'):
            self.x = np.asarray(self.line.full_x)
            self.y = np.asarray(self.line.full_y)
        else:
            self.x, self.y = self.line.get_data()
        self.horizontal_line = self.ax.axhline(color=self.color_curse, lw=1.5, zorder=5)
        self.vertical_line = self.ax.axvline(color=self.color_curse, lw=1.5, zorder=5)
        self.horizontal_line.set_visible(False)
        self.vertical_line.set_visible(False)
        self.vertical_line.set_visible(False)

    def set_add_init_data_to_nearest_sc(self):
        '''Дополнительные параметры для курсора с магнитом к ближайшей точке'''
        self.mapa = max(self.x) / max(self.y)
        self.y_mapped = self.y * self.mapa
        self.xy = np.vstack((self.x, self.y_mapped)).T
        self.max_norma = 0.3 * np.linalg.norm([[min(self.x), min(self.y_mapped)],
                                               [max(self.x), max(self.y_mapped)]])

    def set_cross_hair_visible(self, visible):
        '''Отображаем курсор'''
        need_redraw = self.horizontal_line.get_visible() != visible
        self.horizontal_line.set_visible(visible)
        self.vertical_line.set_visible(visible)
        return need_redraw

    def _toolbar_allows_cursor(self):
        '''Проверяет, можно ли активировать курсор в текущем режиме toolbar.'''
        if self.toolbar is None:
            return True
        mode = getattr(self.toolbar, 'mode', '')
        if hasattr(mode, 'value'):
            mode = mode.value
        return mode not in self.ignore_toolbar_modes

    def _on_draw(self, event=None):
        '''После каждой полной отрисовки пересобираем кэш фона.'''
        self._create_background()

    def _create_background(self):
        '''Снимок фигуры без перекрестия - основа для блиттинга.'''
        if self._creating_background or self.horizontal_line is None:
            return
        self._creating_background = True
        try:
            visible_h = self.horizontal_line.get_visible()
            visible_v = self.vertical_line.get_visible()
            self.horizontal_line.set_visible(False)
            self.vertical_line.set_visible(False)
            self.canvas.draw()
            # снимок всей фигуры: если брать только self.ax.bbox, по краям
            # осей остаётся полоса, которую blit не перекрывает - оттуда рябь
            self._background = self.canvas.copy_from_bbox(self.canvas.figure.bbox)
            self.horizontal_line.set_visible(visible_h)
            self.vertical_line.set_visible(visible_v)
        except (RuntimeError, AttributeError, tk.TclError, ValueError):
            self._background = None
        finally:
            self._creating_background = False

    def _invalidate_background(self):
        '''Сбрасывает кэш - нужен, когда меняется состав отметок.'''
        self._background = None

    def _safe_draw(self):
        '''Перерисовывает только перекрестие поверх кэша фона.'''
        try:
            if self._background is None or self.horizontal_line is None:
                if hasattr(self.ax, 'figure') and hasattr(self.ax.figure, 'canvas'):
                    self.ax.figure.canvas.draw_idle()
                return

            self.canvas.restore_region(self._background)
            self.ax.draw_artist(self.horizontal_line)
            self.ax.draw_artist(self.vertical_line)
            self.canvas.blit(self.canvas.figure.bbox)
        except (RuntimeError, AttributeError, tk.TclError, ValueError):
            try:
                self.ax.figure.canvas.draw_idle()
            except Exception:
                pass

    def leave_event_cross_hiar(self, event):
        '''Убираем курсор при покидании поля'''
        self.set_cross_hair_visible(False)
        self.str_var_plot.set('')
        self._safe_draw()

    def on_mouse_move(self, event):
        '''Перемещение курсора при движении мышки. Выбирается режим притяжения.'''
        if not self._toolbar_allows_cursor():
            if self.horizontal_line is not None and self.vertical_line is not None:
                self.set_cross_hair_visible(False)
                self.str_var_plot.set('')
                self._safe_draw()
            return
        if self.snap_mode == "nearest":
            self.on_mouse_move_nearest(event)
        elif self.snap_mode == "on_x":
            self.on_mouse_move_on_x(event)

    def on_mouse_move_nearest(self, event):
        '''Перемещение курсора при движении мышки. Для ближайшей точки (Евклидово расстояние).'''
        if not event.inaxes:
            self._last_index = None
            need_redraw = self.set_cross_hair_visible(False)
            if need_redraw:
                self._safe_draw()
        else:
            self.set_cross_hair_visible(True)
            x, y = event.xdata, event.ydata
            y *= self.mapa
            xy = np.array([x, y])
            curr_norm = np.linalg.norm(self.xy - xy, axis=1)
            if np.min(curr_norm) > self.max_norma:
                self._last_index = None
                self.leave_event_cross_hiar(None)
                return
            index = np.argmin(curr_norm)
            if index == self._last_index:
                if self.time_array is not None:
                    x, y, t = self.x[index], self.y[index], self.time_array[index]
                    self.str_var_plot.set(f"x={x:.3f},  y={y:.3f},  t={t:.3f}")
                else:
                    x, y = self.x[index], self.y[index]
                    self.str_var_plot.set(f"x={x:.3f},  y={y:.3f}")
                return
            self._last_index = index
            if self.time_array is not None:
                x, y, t = self.x[index], self.y[index], self.time_array[index]
                self.str_var_plot.set(f"x={x:.3f},  y={y:.3f},  t={t:.3f}")
            else:
                x, y = self.x[index], self.y[index]
                self.str_var_plot.set(f"x={x:.3f},  y={y:.3f}")
            self.horizontal_line.set_ydata([y])
            self.vertical_line.set_xdata([x])
            self._safe_draw()

    def on_mouse_move_on_x(self, event):
        '''Перемещение курсора при движении мышки. Магнитится только по оси X (ближайшая точка по X).'''
        if not event.inaxes:
            self._last_index = None
            need_redraw = self.set_cross_hair_visible(False)
            if need_redraw:
                self._safe_draw()
        else:
            self.set_cross_hair_visible(True)
            x_mouse = event.xdata
            
            # Находим ближайшую точку по оси X
            index = min(np.searchsorted(self.x, event.xdata), len(self.x) - 1)

            # Проверяем, не слишком ли далеко точка
            # x_max = max(self.x)
            # x_min = min(self.x)
            # threshold = (x_max - x_min) * 0.1  # 10% от диапазона X
            
            # if x_distances[index] > threshold:
            #     self._last_index = None
            #     self.leave_event_cross_hiar(None)
            #     return
            
            if index == self._last_index:
                x, y = self.x[index], self.y[index]
                self.str_var_plot.set(f"x={x:.3f},  y={y:.3f}")
                return
            
            self._last_index = index
            x, y = self.x[index], self.y[index]
            
            self.str_var_plot.set(f"x={x:.3f},  y={y:.3f}")
            
            self.horizontal_line.set_ydata([y])
            self.vertical_line.set_xdata([x])
            self._safe_draw()

    def on_key_press(self, event):
        '''Обработчик нажатия клавиш (поддерживает русскую раскладку)'''
        if not self._toolbar_allows_cursor():
            return
        if (event.key in ['enter', 'return']) and self._last_index is not None:
            if self.markers_enabled:
                self.add_marker(self._last_index)
            return
        elif event.key in ['backspace', 'delete']:
            self.remove_last_marker()

    def on_figure_enter(self, event):
        '''События: мышь вошла в фигуру - активируем курсор'''
        self.is_focused = True
        try:
            # Попытка установить фокус на canvas
            if hasattr(event, 'widget') and event.widget is not None:
                event.widget.focus()
                # print('here1')
            elif hasattr(self.canvas, 'get_tk_widget'):
                # self.canvas.get_tk_widget().focus()
                # self.fg.get_tk_widget().focus()
                canvas_widget = self.canvas.get_tk_widget()
                canvas_widget.configure(state='normal')
                self.master.after(10, canvas_widget.focus_set())
                self.master.after(10, self.fg.get_tk_widget().focus_set())
                # print('here2')
        except (AttributeError, RuntimeError, TypeError):
            # Если не получилось установить фокус, это не критично
            # print('here3')
            pass



    def on_figure_leave(self, event):
        '''События: мышь вышла из фигуры - деактивируем курсор'''
        self.is_focused = False
        self.leave_event_cross_hiar(event)

    def add_marker(self, index):
        '''Добавить отметку в указанный индекс'''
        if not self.markers_enabled:
            return False
        # Если достигнут лимит - удалить самый первый маркер
        if len(self.markers) >= self.max_markers:
            self._remove_first_marker()
        
        x_val = self.x[index]
        y_val = self.y[index]
        
        # Номер этой отметки (для определения цвета)
        marker_num = len(self.markers)
        color = self.marker_colors[marker_num]
        
        # Нарисовать вертикальную линию
        vertical_line = self.ax.axvline(
            x=x_val,
            color=color,
            linestyle='-',
            linewidth=2.5,
            alpha=0.9,
            zorder=8
        )
        
        # Отобразить текст с координатой X
        y_min, y_max = self.ax.get_ylim()
        text_obj = self.ax.text(
            x_val,
            y_max * 0.95 - marker_num * (y_max - y_min) * 0.05,  # Сдвиг вниз для каждой отметки
            f'#{marker_num+1}: x={x_val:.3f}',
            ha='center',
            va='top',
            bbox=dict(boxstyle='round,pad=0.5', facecolor=color, alpha=0.8, 
                     edgecolor='white', linewidth=1.5),
            fontsize=9,
            color='white' if sum(color) < 1.5 else 'black',  # Черный текст для ярких цветов
            weight='bold',
            zorder=9
        )
        
        # Нарисовать точку
        point, = self.ax.plot([x_val], [y_val], 'o', color=color, markersize=10, zorder=10)
        
        # Сохранить отметку
        marker_data = {
            'index': index,
            'x': x_val,
            'y': y_val,
            'marker_num': marker_num,
            'color': color,
            'line': vertical_line,
            'text': text_obj,
            'point': point
        }
        
        if self.time_array is not None:
            marker_data['t'] = self.time_array[index]
        
        self.markers.append(marker_data)
        
        # Вызвать callbacks
        if self.on_marker_added:
            self.on_marker_added(x_val, y_val, index, marker_num + 1)
        
        if self.on_markers_changed:
            self.on_markers_changed(self.get_markers_list())
        
        self._invalidate_background()
        self._safe_draw()
        
        return True

    def _remove_first_marker(self):
        '''Удалить первый (самый старый) маркер и пересчитать нумерацию остальных'''
        if not self.markers:
            return False
        
        # Удалить первый маркер
        first_marker = self.markers.pop(0)
        
        # Удалить визуализацию первого маркера
        first_marker['line'].remove()
        first_marker['text'].remove()
        first_marker['point'].remove()
        
        # Пересчитать marker_num и цвета для оставшихся маркеров
        y_min, y_max = self.ax.get_ylim()
        for i, marker in enumerate(self.markers):
            old_marker_num = marker['marker_num']
            new_marker_num = i
            
            # Обновить номер и цвет
            marker['marker_num'] = new_marker_num
            new_color = self.marker_colors[new_marker_num]
            marker['color'] = new_color
            
            # Обновить цвет линии
            marker['line'].set_color(new_color)
            
            # Обновить цвет и текст метки
            marker['text'].remove()
            text_obj = self.ax.text(
                marker['x'],
                y_max * 0.95 - new_marker_num * (y_max - y_min) * 0.05,
                f'#{new_marker_num+1}: x={marker["x"]:.3f}',
                ha='center',
                va='top',
                bbox=dict(boxstyle='round,pad=0.5', facecolor=new_color, alpha=0.8, 
                         edgecolor='white', linewidth=1.5),
                fontsize=9,
                color='white' if sum(new_color) < 1.5 else 'black',
                weight='bold',
                zorder=9
            )
            marker['text'] = text_obj
            
            # Обновить цвет точки
            marker['point'].set_color(new_color)
        
        print(f"🗑️ Старейший маркер удален. Осталось маркеров: {len(self.markers)}")
        
        # Обновить UI
        if self.on_markers_changed:
            self.on_markers_changed(self.get_markers_list())
        
        return True

    def remove_last_marker(self):
        '''Удалить последнюю добавленную отметку (Backspace)'''
        if not self.markers:
            print("ℹ️ Отметок нет для удаления")
            return False
        
        marker = self.markers.pop()
        
        # Удалить визуализацию
        marker['line'].remove()
        marker['text'].remove()
        marker['point'].remove()
        
        if self.on_markers_changed:
            self.on_markers_changed(self.get_markers_list())
        
        self._invalidate_background()
        self._safe_draw()
        
        print(f"🗑️ Удалена отметка #{marker['marker_num']+1}")
        return True

    def clear_all_markers(self):
        '''Очистить все отметки'''
        for marker in self.markers:
            marker['line'].remove()
            marker['text'].remove()
            marker['point'].remove()
        
        self.markers.clear()
        
        if self.on_markers_changed:
            self.on_markers_changed(self.get_markers_list())
        
        self._invalidate_background()
        self._safe_draw()
        
        print("🗑️ Все отметки удалены")

    def get_markers_list(self):
        '''Получить список всех отметок'''
        result = []
        for marker in self.markers:
            item = {
                'number': marker['marker_num'] + 1,
                'index': marker['index'],
                'x': marker['x'],
                'y': marker['y'],
                'color': marker['color']
            }
            if 't' in marker:
                item['t'] = marker['t']
            result.append(item)
        return result

    def get_marker_range(self, marker1_num=1, marker2_num=2):
        '''Получить диапазон между двумя отметками'''
        if len(self.markers) < 2:
            print("⚠️ Нужно минимум 2 отметки для создания диапазона")
            return None
        
        if marker1_num < 1 or marker1_num > len(self.markers) or \
           marker2_num < 1 or marker2_num > len(self.markers):
            print(f"⚠️ Неверный номер отметки. Доступно: 1-{len(self.markers)}")
            return None
        
        m1 = self.markers[marker1_num - 1]
        m2 = self.markers[marker2_num - 1]
        
        x_min = min(m1['x'], m2['x'])
        x_max = max(m1['x'], m2['x'])
        
        return {
            'x_min': x_min,
            'x_max': x_max,
            'width': x_max - x_min,
            'marker1': marker1_num,
            'marker2': marker2_num,
            'indices': [m1['index'], m2['index']]
        }

    def get_marker_coordinates(self, marker_num):
        '''Получить координаты конкретного маркера
        
        Args:
            marker_num: номер маркера (1-based index)
            
        Returns:
            dict: {'x': x_val, 'y': y_val, 'index': index, 't': time (если доступно)}
            или None если маркер не найден
        '''
        if marker_num < 1 or marker_num > len(self.markers):
            return None
        
        marker = self.markers[marker_num - 1]
        result = {
            'x': marker['x'],
            'y': marker['y'],
            'index': marker['index']
        }
        if 't' in marker:
            result['t'] = marker['t']
        return result

    def get_all_coordinates(self):
        '''Получить координаты всех маркеров в виде списка кортежей
        
        Returns:
            list: [(x1, y1), (x2, y2), ...]
        '''
        return [(m['x'], m['y']) for m in self.markers]

    def get_coordinates_as_dict(self):
        '''Получить координаты всех маркеров в виде словаря
        
        Returns:
            dict: {'marker_1': {'x': ..., 'y': ...}, 'marker_2': {...}, ...}
        '''
        result = {}
        for i, marker in enumerate(self.markers):
            key = f'marker_{i + 1}'
            result[key] = {
                'x': marker['x'],
                'y': marker['y'],
                'index': marker['index']
            }
            if 't' in marker:
                result[key]['t'] = marker['t']
        return result

    def get_xy_array(self):
        '''Получить координаты как numpy массив
        
        Returns:
            np.ndarray: массив формы (N, 2) где N - количество маркеров
                       каждая строка [x, y]
        '''
        if not self.markers:
            return np.array([]).reshape(0, 2)
        coordinates = [[m['x'], m['y']] for m in self.markers]
        return np.array(coordinates)

    def get_x_coordinates(self):
        '''Получить только X координаты всех маркеров
        
        Returns:
            list: [x1, x2, x3, ...]
        '''
        return [m['x'] for m in self.markers]

    def get_y_coordinates(self):
        '''Получить только Y координаты всех маркеров
        
        Returns:
            list: [y1, y2, y3, ...]
        '''
        return [m['y'] for m in self.markers]

    def disconnect(self):
        '''Отключить обработчик событий'''
        try:
            self.canvas.mpl_disconnect(self.cid_key)
        except:
            pass
        self.clear_all_markers()
