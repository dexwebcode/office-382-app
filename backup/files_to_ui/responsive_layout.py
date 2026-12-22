"""
Динамическое масштабирование интерфейса, свёрстанного абсолютным place().

Вёрстка остаётся в "проектных" координатах (1800x925). Модуль:
  * держит страницу целиком как единый прямоугольник с сохранением пропорций
    (letterbox) - центрирует её в окне и задаёт размер design * k;
  * пересчитывает координаты, размеры и шрифты всех place-виджетов внутри;
  * масштабирует таблицы EditableTabel и стили ttk.

k = min(w/design_w, h/design_h), поэтому пропорции никогда не плывут.

Использование:

    self.scaler = ResponsiveScaler(self, container, 1800, 925)
    ...создание страниц...
    self.scaler.set_pages(self.frames.values())
    self.scaler.attach()

Внутрь Treeview и тулбара matplotlib модуль не заходит: там виджеты
позиционируются динамически по реальным пикселям.
"""

import tkinter as tk
from tkinter import ttk

import customtkinter


class ResponsiveScaler:

    def __init__(self,
                 window,
                 container,
                 design_w: int = 1800,
                 design_h: int = 925,
                 min_scale: float = 0.4,
                 max_scale: float = 2.0,
                 debounce_ms: int = 60):
        self.window = window
        self.container = container
        self.design_w = float(design_w)
        self.design_h = float(design_h)
        self.min_scale = min_scale
        self.max_scale = max_scale
        self.debounce_ms = debounce_ms

        self.scale = 1.0

        self._pages = []
        self._page_ids = set()
        self._geom = {}
        self._alive = {}
        self._fonts_ctk = {}
        self._fonts_tuple = {}
        self._tables = []
        self._tables_seen = set()
        self._ttk_styles = []
        self._after_id = None
        self._busy = False

        # собственное масштабирование CustomTkinter отключаем,
        # иначе координаты пересчитывались бы дважды
        customtkinter.set_widget_scaling(1.0)
        customtkinter.set_window_scaling(1.0)

    # ------------------------------------------------------------------ #
    # регистрация
    # ------------------------------------------------------------------ #
    def set_pages(self, pages):
        """Фреймы-страницы: масштабируются целиком и центрируются в окне."""
        self._pages = list(pages)
        self._page_ids = {id(p) for p in self._pages}

    def register_table(self, table, fonts_size, headings=None, widths=None):
        self._tables_seen.add(id(table))
        self._tables.append((table,
                             list(fonts_size),
                             list(headings) if headings else None,
                             list(widths) if widths else None))

    def register_ttk_style(self, style, name, font_size, heading_size, rowheight):
        self._ttk_styles.append((style, name, font_size, heading_size, rowheight))

    # ------------------------------------------------------------------ #
    # запуск
    # ------------------------------------------------------------------ #
    def attach(self):
        self.container.update_idletasks()
        self._capture(self.container)
        self.window.bind('<Configure>', self._on_configure, add='+')
        self.apply(self._calc_scale(), force=True)

    # ------------------------------------------------------------------ #
    # обход дерева
    # ------------------------------------------------------------------ #
    def _is_opaque(self, widget) -> bool:
        if isinstance(widget, ttk.Treeview):
            return True
        return widget.__class__.__name__ in ('NavigationToolbar2Tk', 'Toolbar')

    def _capture(self, parent):
        for child in parent.winfo_children():
            if id(child) not in self._page_ids and child.winfo_manager() == 'place':
                self._remember(child)
            self._remember_font(child)
            self._autoregister_table(child)
            if not self._is_opaque(child):
                self._capture(child)

    def _autoregister_table(self, widget):
        """EditableTabel сам запоминает базовые размеры - см. editable_table.py."""
        if not isinstance(widget, ttk.Treeview) or id(widget) in self._tables_seen:
            return
        base_fonts = getattr(widget, '_base_fonts_size', None)
        if base_fonts:
            self.register_table(widget, base_fonts,
                                getattr(widget, '_base_headings', None),
                                getattr(widget, '_base_widths', None))

    @staticmethod
    def _num(value, default=None):
        try:
            return float(value)
        except (TypeError, ValueError):
            return default

    def _remember(self, widget):
        key = id(widget)
        if key in self._geom:
            return
        self._alive[key] = widget
        info = widget.place_info()

        pw = self._num(info.get('width'))
        ph = self._num(info.get('height'))

        # размер, заданный самому виджету (CTk-виджеты знают свои width/height)
        cfg_w = cfg_h = None
        if isinstance(widget, customtkinter.CTkBaseClass):
            cfg_w = self._num(widget.cget('width'))
            cfg_h = self._num(widget.cget('height'))
            # width=0 у CTkSegmentedButton = "подбирай ширину по тексту",
            # такой виджет размер получает сам
            if not cfg_w or not cfg_h:
                cfg_w = cfg_h = None

        self._geom[key] = {
            'x': self._num(info.get('x'), 0.0),
            'y': self._num(info.get('y'), 0.0),
            'relx': info.get('relx') or '',
            'rely': info.get('rely') or '',
            'relwidth': info.get('relwidth') or '',
            'relheight': info.get('relheight') or '',
            'anchor': info.get('anchor') or 'nw',
            'place_w': pw,
            'place_h': ph,
            'cfg_w': cfg_w,
            'cfg_h': cfg_h,
        }

    def _remember_font(self, widget):
        try:
            font = widget.cget('font')
        except Exception:
            return
        if isinstance(font, customtkinter.CTkFont):
            self._fonts_ctk.setdefault(id(font), (font, font.cget('size')))
        elif isinstance(font, (tuple, list)) and len(font) >= 2:
            base = self._num(font[1])
            if base is None:
                return
            self._fonts_tuple.setdefault(
                id(widget), (widget, font[0], int(base), tuple(font[2:])))

    # ------------------------------------------------------------------ #
    # реакция на изменение размера
    # ------------------------------------------------------------------ #
    def _on_configure(self, event=None):
        if event is not None and event.widget is not self.window:
            return
        if self._after_id is not None:
            self.window.after_cancel(self._after_id)
        self._after_id = self.window.after(self.debounce_ms, self._deferred)

    def _deferred(self):
        self._after_id = None
        self.apply(self._calc_scale())

    def _calc_scale(self) -> float:
        w = max(self.container.winfo_width(), 1)
        h = max(self.container.winfo_height(), 1)
        k = min(w / self.design_w, h / self.design_h)
        return max(self.min_scale, min(self.max_scale, k))

    def apply(self, k: float, force: bool = False):
        if self._busy or (not force and abs(k - self.scale) < 0.005):
            return
        self._busy = True
        try:
            self.scale = k
            # виджеты, созданные после attach(), размещены в проектных
            # координатах - подхватываем их на лету
            self._capture(self.container)
            self._apply_pages(k)
            self._apply_geometry(k)
            self._apply_fonts(k)
            self._apply_tables(k)
            self._apply_ttk_styles(k)
        finally:
            self._busy = False

    def _apply_pages(self, k):
        w = max(1, int(round(self.design_w * k)))
        h = max(1, int(round(self.design_h * k)))
        for page in self._pages:
            try:
                if page.winfo_exists():
                    page.place(relx=0.5, rely=0.5, anchor='center')
                    page.configure(width=w, height=h)
            except tk.TclError:
                pass

    def _apply_geometry(self, k):
        for key, g in list(self._geom.items()):
            widget = self._widget_by_key(key)
            if widget is None:
                continue

            kwargs = {'anchor': g['anchor']}
            if g['relx'] != '':
                kwargs['relx'] = g['relx']
            else:
                kwargs['x'] = int(round(g['x'] * k))
            if g['rely'] != '':
                kwargs['rely'] = g['rely']
            else:
                kwargs['y'] = int(round(g['y'] * k))

            if g['relwidth'] != '':
                kwargs['relwidth'] = g['relwidth']
            elif g['place_w']:
                kwargs['width'] = max(1, int(round(g['place_w'] * k)))
            if g['relheight'] != '':
                kwargs['relheight'] = g['relheight']
            elif g['place_h']:
                kwargs['height'] = max(1, int(round(g['place_h'] * k)))

            # CTk-виджеты не принимают width/height в place() -
            # им размер задаётся только через configure()
            if isinstance(widget, customtkinter.CTkBaseClass):
                size = {}
                if 'width' in kwargs:
                    size['width'] = kwargs.pop('width')
                if 'height' in kwargs:
                    size['height'] = kwargs.pop('height')
                if size:
                    try:
                        widget.configure(**size)
                    except Exception:
                        pass

            try:
                widget.place_configure(**kwargs)
            except tk.TclError:
                self._geom.pop(key, None)
                continue

            # виджеты без явного размера в place() масштабируем через
            # собственные width/height - так CTkSegmentedButton и прочие
            # самоподбирающиеся виджеты остаются самоподбирающимися
            if g['place_w'] is None and g['cfg_w']:
                try:
                    widget.configure(width=max(1, int(round(g['cfg_w'] * k))),
                                     height=max(1, int(round(g['cfg_h'] * k))))
                except Exception:
                    pass

    def _widget_by_key(self, key):
        widget = self._alive.get(key)
        if widget is None:
            return None
        try:
            if not widget.winfo_exists():
                self._geom.pop(key, None)
                self._alive.pop(key, None)
                return None
        except tk.TclError:
            return None
        return widget

    def _apply_fonts(self, k):
        for font, base in self._fonts_ctk.values():
            try:
                font.configure(size=self._scaled_size(base, k))
            except Exception:
                pass
        for widget, family, base, tail in list(self._fonts_tuple.values()):
            try:
                if widget.winfo_exists():
                    widget.configure(font=(family, self._scaled_size(base, k)) + tail)
            except Exception:
                pass

    @staticmethod
    def _scaled_size(base, k):
        # у tk отрицательный размер = размер в пикселях, знак сохраняем
        sign = -1 if base < 0 else 1
        return sign * max(6, int(round(abs(base) * k)))

    def _apply_tables(self, k):
        for table, fonts_size, headings, widths in self._tables:
            try:
                if not table.winfo_exists():
                    continue
                table.set_style([max(6, int(round(v * k))) for v in fonts_size])
                if headings and widths:
                    table.set_headings_size(
                        headings, [max(20, int(round(w * k))) for w in widths])
            except Exception:
                pass

    def _apply_ttk_styles(self, k):
        for style, name, f_main, f_head, rowheight in self._ttk_styles:
            try:
                style.configure(name, font=('Recoleta', max(6, int(round(f_main * k)))))
                style.configure(name + '.Heading',
                                font=('Recoleta', max(6, int(round(f_head * k))), 'bold'))
                style.configure(name, rowheight=max(10, int(round(rowheight * k))))
            except Exception:
                pass


def fit_window_to_screen(window, design_w=1800, design_h=925, margin=0.92):
    """Стартовый размер окна под экран, с сохранением пропорций вёрстки."""
    screen_w = window.winfo_screenwidth()
    screen_h = window.winfo_screenheight()

    k = min(1.0,
            (screen_w * margin) / design_w,
            (screen_h * margin) / design_h)
    w = int(design_w * k)
    h = int(design_h * k)

    x = max(0, (screen_w - w) // 2)
    y = max(0, (screen_h - h) // 2 - 30)
    window.geometry(f"{w}x{h}+{x}+{y}")
    return w, h


def debounce_canvas_resize(canvas, delay_ms=120):
    """
    Убирает подтормаживание при растягивании окна.

    FigureCanvasTkAgg перерисовывает фигуру на КАЖДОЕ событие <Configure>,
    то есть на каждый пиксель перетаскивания рамки. Здесь штатный обработчик
    подменяется отложенным: пока размер меняется, содержимое холста стирается
    (остаётся ровная заливка цветом фигуры), а полная отрисовка выполняется
    один раз через delay_ms после остановки. Без стирания на новых, ещё не
    перерисованных участках холста остаётся мусор от старого растра.
    """
    widget = canvas.get_tk_widget()
    original_resize = canvas.resize
    state = {'after_id': None, 'blanked': False}

    def figure_bg():
        try:
            rgba = canvas.figure.get_facecolor()
            return '#%02x%02x%02x' % tuple(int(round(c * 255)) for c in rgba[:3])
        except Exception:
            return None

    def blank():
        """Прячем фигуру на время движения рамки."""
        try:
            widget.delete('all')
            color = figure_bg()
            if color:
                widget.configure(background=color)
            state['blanked'] = True
        except Exception:
            pass

    def deferred(event):
        state['after_id'] = None
        state['blanked'] = False
        try:
            original_resize(event)
        except Exception as error:
            print('resize:', error)

    def on_configure(event):
        if not state['blanked']:
            blank()
        if state['after_id'] is not None:
            widget.after_cancel(state['after_id'])
        state['after_id'] = widget.after(delay_ms, lambda e=event: deferred(e))

    widget.unbind('<Configure>')
    widget.bind('<Configure>', on_configure)
    return widget
