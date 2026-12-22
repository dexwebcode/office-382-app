import numpy as np
import customtkinter
import os, shutil, re
from tkinter import messagebox as mb
from CTkMessagebox import CTkMessagebox
import tkinter as tk
import matplotlib.pyplot as plt
from scipy import interpolate


class SnappingCursorTest:

    def __init__(self, master: customtkinter.CTkFrame,
                ax: plt,
                str_var_plot: tk.StringVar,
                line: plt,
                time_array: np.ndarray = None,
                interp_foo: interpolate.RegularGridInterpolator = None,
                coeff_name: str = None):
        '''
        Перекрестный курсор с магнитом к ближайше точке.
        '''
        #
        self.color_curse = AdditionalFunctions.get_text_theme_color(master)
        #
        self.ax = ax
        self.line = line
        self.str_var_plot = str_var_plot
        self.time_array = time_array
        self.interp_foo = interp_foo
        self.coeff_name = coeff_name
        self._last_index = None

    def set_init_data_to_sc(self):
        '''Получение данных с линии, вызывается 1 раз, при использовании курсоров.'''
        self.x, self.y = self.line.get_data()
        self.horizontal_line = self.ax.axhline(color=self.color_curse, lw=1.5, zorder=5)
        self.vertical_line = self.ax.axvline(color=self.color_curse, lw=1.5, zorder=5)
        self.horizontal_line.set_visible(False)
        self.vertical_line.set_visible(False)

    def set_add_init_data_to_nearest_sc(self):
        '''Дополнительные параметры для курсора с магнитом к ближайше точке (не сортированный массив Х)'''
        self.mapa = max(self.x)/max(self.y)
        self.y_mapped = self.y*self.mapa
        self.xy = np.vstack((self.x, self.y_mapped)).T
        self.max_norma = 0.3*np.linalg.norm([[min(self.x), min(self.y_mapped)],
                                         [max(self.x), max(self.y_mapped)]])

    def set_cross_hair_visible(self, visible):
        '''Отображаем курсор'''
        need_redraw = self.horizontal_line.get_visible() != visible
        self.horizontal_line.set_visible(visible)
        self.vertical_line.set_visible(visible)
        return need_redraw

    def leave_event_cross_hiar(self, event):
        '''Убираем курсор при покидании поля'''
        self.set_cross_hair_visible(False)
        self.str_var_plot.set('')
        self.ax.figure.canvas.draw_idle()
  
    def leave_event_only_data(self, event):
        '''Убираем значения при покидании поля, только для дата-курсора'''
        self.str_var_plot.set('')

    def on_mouse_move_sorted(self, event):
        '''Перемещение курсора при движении мышки. При условии, что массив Х отсортирован.'''
        if not event.inaxes:
            self._last_index = None
            need_redraw = self.set_cross_hair_visible(False)
            if need_redraw:
                self.ax.figure.canvas.draw_idle()
        else:
            self.set_cross_hair_visible(True)
            x, y = event.xdata, event.ydata
            index = min(np.searchsorted(self.x, x), len(self.x) - 1)
            if index == self._last_index:
                x, y = self.x[index], self.y[index]
                self.str_var_plot.set(f"x={x:.3f},  y={y:.2f}")
                return
            self._last_index = index
            x, y = self.x[index], self.y[index]
            self.horizontal_line.set_ydata([y])
            self.vertical_line.set_xdata([x])
            self.str_var_plot.set(f"x={x:.3f},  y={y:.2f}")
            self.ax.figure.canvas.draw_idle()

    def on_mouse_move_nearest(self, event):
        '''Перемещение курсора при движении мышки. Для ближайше точки, норма.'''
        if not event.inaxes:
            self._last_index = None
            need_redraw = self.set_cross_hair_visible(False)
            if need_redraw:
                self.ax.figure.canvas.draw_idle()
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
                x, y, t = self.x[index], self.y[index], self.time_array[index]
                self.str_var_plot.set(f"x={x:.3f},  y={y:.3f},  t={t:.3f}")
                return 
            self._last_index = index
            x, y, t = self.x[index], self.y[index], self.time_array[index]
            self.horizontal_line.set_ydata([y])
            self.vertical_line.set_xdata([x])
            self.str_var_plot.set(f"x={x:.3f},  y={y:.3f},  t={t:.3f}")
            self.ax.figure.canvas.draw_idle()

    def on_mouse_move_data(self, event):
        '''Перемещение курсора при движении мышки. Только отбражение данных без курсора.'''
        if not event.inaxes:
            return
        else:
            x, y = event.xdata, event.ydata
            z = self.interp_foo((x, y))
            self.str_var_plot.set(f"x={x:.3f},  y={y:.3f},  {self.coeff_name}={z:.3f}")





class AdditionalFunctions:
    '''Дополнительные функции для построения пользоватльского интерфейса.'''
    @staticmethod
    def get_text_theme_color(myself):
        '''Цвет переднего фона CTkFrame.'''
        if customtkinter.CTkFrame._get_appearance_mode(myself) == 'light':
            return 'black'
        else:
            return 'white'

    @staticmethod
    def get_main_color(myself):
        '''Цвет переднего фона CTkFrame.'''
        if customtkinter.CTkFrame._get_appearance_mode(myself) == 'light':
            return '#CFCFCF'
        else:
            return '#333333'
    
    @staticmethod
    def get_add_color(myself):
        '''Цвет заднего фона CTkFrame.'''
        if customtkinter.CTkFrame._get_appearance_mode(myself) == 'light':
            return '#DBDBDB'
        else:
            return '#2B2B2B'

    @staticmethod
    def get_main_color_toplevel(myself):
        '''Цвет переднего фона ToplevelCTk.'''
        if customtkinter.CTkToplevel._get_appearance_mode(myself) == 'light':
            return '#EBEBEB'
        else:
            return '#242424'
        
    @staticmethod
    def change_ticks(myself, axis_link, dem):
        '''Смена цвета сетки и подписей для графиков.'''
        def get_theme():
            if customtkinter.CTkToplevel._get_appearance_mode(myself) == 'light':
                return 'black'
            else:
                return '#EBEBEB'    

        if dem == 2:
            axis_link.tick_params(axis='x', colors=get_theme())
            axis_link.tick_params(axis='y', colors=get_theme())
            axis_link.xaxis.label.set_color(get_theme())
            axis_link.yaxis.label.set_color(get_theme())
        elif dem == 3:
            axis_link.tick_params(axis='x', colors=get_theme())
            axis_link.tick_params(axis='y', colors=get_theme())
            axis_link.tick_params(axis='z', colors=get_theme())