# =====================================================================
#  Макет мобильного приложения «Учёт изделий — статистика» на Flet
#
#  Просмотр на компьютере:   flet run main.py
#     (или python main.py) — откроется окно размером с телефон.
#  Вживую на телефоне:       установить приложение «Flet» из магазина,
#     на ПК: flet run --android main.py → отсканировать QR-код
#     (ПК и телефон в одной Wi-Fi сети).
#  APK:                      flet build apk   (из этой папки)
#
#  Идея Flet: экран = дерево «контролов» (Column, Row, Text, Container).
#  Меняешь свойства контрола → вызываешь page.update() → экран обновился.
# =====================================================================

import flet as ft

# ---------------------------------------------------------------------
# 1. ДАННЫЕ (пока тестовые; потом — чтение registry.sqlite через sqlite3)
# ---------------------------------------------------------------------
IZDELIYA = [
    # номер,      тип,         статус,          отверждение, ч
    ("ПРК.01",    "Паркер",    "Испытано",      146),
    ("ПРК.02",    "Паркер",    "В наличии",     148),
    ("ПРК.03",    "Паркер",    "Брак",          159),
    ("ГП.01",     "Гаприя",    "Тест",          142),
    ("ПДЛНК.01",  "Подельник", "Идёт на Лунь",  150),
    ("ЛН.01",     "Лунь",      "Испытано",      145),
    ("ЛН.02",     "Лунь",      "В наличии",     147),
]

# Цвета пишем строками "#RRGGBB" — так не зависим от версии Flet.
CVET_STATUSA = {
    "Идёт на Лунь": "#90CAF9",   # голубой
    "Испытано":     "#A5D6A7",   # зелёный
    "Тест":         "#FFCCBC",   # персиковый
    "Брак":         "#BDBDBD",   # серый
}
NORMA_CH = 150                    # выше — продлённое отверждение
MIN_Y, MAX_Y = 130, 165           # шкала графика
VYSOTA_GRAFIKA = 150              # высота области графика, px


# ---------------------------------------------------------------------
# 2. КИРПИЧИКИ ЭКРАНА — обычные функции, возвращающие контролы
# ---------------------------------------------------------------------
def itog(podpis, znachenie):
    """Одна цифра в карточке итогов."""
    return ft.Column(
        [ft.Text(znachenie, size=22, weight=ft.FontWeight.BOLD),
         ft.Text(podpis, size=12, color="#757575")],
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=0,
    )


def grafik(izdeliya):
    """Столбчатая диаграмма из обычных прямоугольников (Container).
    Без библиотек графиков — проще и работает в любой версии Flet.
    Столбцы стоят в Row и прижаты к низу (vertical_alignment=END)."""
    stolbcy = []
    for nomer, tip, status, ch in izdeliya:
        h = VYSOTA_GRAFIKA * (ch - MIN_Y) / (MAX_Y - MIN_Y)
        stolbcy.append(
            ft.Container(
                height=h,
                expand=True,                       # столбцы делят ширину поровну
                bgcolor="#E57373" if ch > NORMA_CH else "#64B5F6",
                border_radius=4,
                tooltip=f"{nomer}: {ch} ч",        # подсказка при наведении/долгом тапе
            )
        )
    # Линия нормы: Stack кладёт элементы друг на друга, top задаёт отступ сверху.
    y_normy = VYSOTA_GRAFIKA * (1 - (NORMA_CH - MIN_Y) / (MAX_Y - MIN_Y))
    return ft.Stack(
        [
            ft.Row(stolbcy, spacing=6, height=VYSOTA_GRAFIKA,
                   vertical_alignment=ft.CrossAxisAlignment.END),
            ft.Container(height=2, bgcolor="#000000", top=y_normy, left=0, right=0),
        ],
        height=VYSOTA_GRAFIKA,
    )


def plitka(izd):
    """Строка списка — плитка изделия с цветом статуса."""
    nomer, tip, status, ch = izd
    return ft.Container(
        content=ft.Row(
            [
                ft.Column([ft.Text(nomer, weight=ft.FontWeight.BOLD),
                           ft.Text(f"{tip} · {status}", size=12)], spacing=0),
                ft.Text(f"{ch} ч", size=16),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        ),
        bgcolor=CVET_STATUSA.get(status, "#FFFFFF"),
        border_radius=8,
        padding=10,
    )


# ---------------------------------------------------------------------
# 3. ГЛАВНАЯ ФУНКЦИЯ — Flet вызывает её и передаёт page (окно/экран)
# ---------------------------------------------------------------------
def main(page: ft.Page):
    page.title = "Учёт изделий"
    page.padding = 12
    page.bgcolor = "#F5F5F5"
    page.theme_mode = ft.ThemeMode.LIGHT

    # На ПК — окно как у телефона. На телефоне эти строки ничего не делают.
    try:
        page.window.width = 380
        page.window.height = 760
    except AttributeError:          # очень старые версии Flet
        pass

    sostoyanie = {"tip": "Все"}     # выбранный фильтр

    # Контейнеры, содержимое которых будем менять при смене фильтра:
    ryad_filtra = ft.Row(spacing=6, scroll=ft.ScrollMode.AUTO)
    kartochka = ft.Container(bgcolor="#FFFFFF", border_radius=8, padding=10)
    oblast_grafika = ft.Container()
    spisok = ft.ListView(spacing=6, expand=True)   # прокручиваемый список

    tipy = ["Все"] + sorted({z[1] for z in IZDELIYA})

    def vybrat(tip):
        sostoyanie["tip"] = tip
        obnovit()

    def obnovit():
        """Пересобрать изменяемые части экрана под текущий фильтр."""
        t = sostoyanie["tip"]
        vidimye = IZDELIYA if t == "Все" else [z for z in IZDELIYA if z[1] == t]
        chasy = [z[3] for z in vidimye]

        # фильтр: кнопки-«чипы», выбранный — синий
        ryad_filtra.controls = [
            ft.Container(
                content=ft.Text(tip, size=12,
                                color="#FFFFFF" if tip == t else "#212121"),
                bgcolor="#1E88E5" if tip == t else "#E0E0E0",
                border_radius=16,
                # ft.Padding(...) с именами сторон работает и в старых, и в новых версиях Flet
                padding=ft.Padding(left=12, top=6, right=12, bottom=6),
                on_click=lambda e, tip=tip: vybrat(tip),   # tip=tip — важно!
            )
            for tip in tipy
        ]

        # итоги
        sred = f"{sum(chasy) / len(chasy):.1f}" if chasy else "0"
        kartochka.content = ft.Row(
            [itog("Всего", str(len(vidimye))),
             itog("Сред., ч", sred),
             itog("Макс., ч", str(max(chasy, default=0)))],
            alignment=ft.MainAxisAlignment.SPACE_AROUND,
        )

        oblast_grafika.content = grafik(vidimye)
        spisok.controls = [plitka(z) for z in vidimye]

        page.update()                # ← без этого изменения не появятся

    # Собираем экран сверху вниз
    page.add(
        ft.Text("Статистика изделий", size=20, weight=ft.FontWeight.BOLD),
        ryad_filtra,
        kartochka,
        ft.Text("Отверждение, ч", weight=ft.FontWeight.BOLD),
        oblast_grafika,
        spisok,
    )
    obnovit()


# ---------------------------------------------------------------------
# 4. ЗАПУСК. В новых версиях Flet — ft.run, в старых — ft.app.
# ---------------------------------------------------------------------
if __name__ == "__main__":
    if hasattr(ft, "run"):
        ft.run(main)
    else:
        ft.app(target=main)
