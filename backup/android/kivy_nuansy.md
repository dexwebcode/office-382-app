# Kivy-макет: как смотреть и собрать под Android

## Просмотр на компьютере (Windows тоже)

```
pip install kivy
python main.py
```

Откроется окно 360×740 — так выглядит экран телефона. Правишь код, перезапускаешь.
Полезно:
- `python main.py -m screen:phone_samsung_galaxy_s5,portrait` — эмуляция конкретного телефона (плотность, размер);
- `F1` в окне — настройки Kivy; модуль `-m inspector` + `Ctrl+E` — инспектор виджетов (как DevTools).

## Сборка APK

Buildozer работает **только в Linux**. На Windows — через **WSL** (Ubuntu из Microsoft Store):

```
pip install buildozer cython
sudo apt install -y git zip unzip openjdk-17-jdk autoconf libtool pkg-config zlib1g-dev libncurses-dev libffi-dev libssl-dev
cd папка_с_main.py
buildozer init            # создаст buildozer.spec
buildozer -v android debug
```

В `buildozer.spec` поправить:
- `title = Учёт изделий`, `package.name = uchet`, `package.domain = org.lab`
- `requirements = python3,kivy` (+ `kivymd`, если подключишь)
- `source.include_exts = py,png,jpg,kv,sqlite` — чтобы база попала в APK

Первая сборка долгая (30–60 мин, качает SDK/NDK). APK появится в `bin/`, его переслать на телефон и установить.

## Нюансы Kivy

- **Кириллица**: стандартный шрифт Roboto её держит; если где-то квадратики — подключить свой .ttf через `font_name`.
- **Внешний вид «не родной»**: голый Kivy выглядит как игра. Для привычного вида Android — **KivyMD** (Material-кнопки, карточки, нижняя навигация).
- **matplotlib на телефоне** — тяжёлый, сборка капризная. Графики либо рисовать на canvas (как в макете), либо `kivy_garden.graph`.
- **Нет автоматической перерисовки**: при смене данных обновлять виджеты вручную (`obnovit()` в макете) или через Kivy Properties.
- **Разметка .kv** — отдельный язык описания интерфейса; макет специально без него, всё в Python, чтобы было понятнее. Когда освоишься, вёрстку удобно вынести в `.kv`.
- **Данные**: `sqlite3` работает на Android; файл базы копировать в `App.user_data_dir` (папка приложения), открывать только на чтение.
- **tkinter-модули из основного приложения не переносятся** — переиспользуется только логика (`db.py`, `tp_calc.py`), интерфейс пишется заново.

## Структура main.py

1. Данные и цвета статусов.
2. `Plashka` — блок с цветным скруглённым фоном.
3. `GrafikStolbcy` — столбцы отверждения на canvas, линия 150 ч, продлённые красным.
4. `EkranStatistiki` — фильтр по типу → итоги → график → прокручиваемый список плиток.
5. `UchetApp` — запуск.
