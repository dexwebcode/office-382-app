# -*- coding: utf-8 -*-
"""
Масштаб интерфейса.

Автомасштаб CTk отключён (как в fire_test_app): с ним поля ввода в таблице уезжали
от ячеек. Взамен - свой единый коэффициент K: CTk-виджеты масштабируются через
set_widget_scaling, а таблицы, плитки и график берут K явно.
По умолчанию K подбирается по ширине экрана, в настройках можно задать 100-175 %.
"""

import customtkinter

K = 1.0
CHOICES = ["Авто", "100 %", "115 %", "125 %", "150 %", "175 %", "200 %", "250 %"]


def system_dpi_scale(root) -> float:
    """Масштаб Windows (100 % = 1.0, 150 % = 1.5). Берём у системы напрямую:
    winfo_fpixels после «tk scaling 1.33» всегда показывает 96 dpi."""
    try:
        import ctypes
        return ctypes.windll.user32.GetDpiForSystem() / 96.0
    except Exception:
        return root.winfo_fpixels("1i") / 96.0


def detect(root, setting: str | None) -> float:
    if setting and setting != "Авто":
        try:
            return float(setting.replace("%", "").strip()) / 100
        except ValueError:
            pass
    # «Авто»: от разрешения (высота экрана / 1080 - на 4K выйдет 2.0, пропорции как
    # на Full HD) или масштаб Windows - что больше
    by_resolution = root.winfo_screenheight() / 1080.0
    k = max(system_dpi_scale(root), by_resolution)
    return round(max(1.0, min(2.5, k)) * 20) / 20


def apply(root, setting: str | None) -> float:
    global K
    K = detect(root, setting)
    customtkinter.set_widget_scaling(K)
    return K


def px(value) -> int:
    """Размер в пикселях с учётом масштаба (для tk-виджетов и таблиц)."""
    return int(round(value * K))
