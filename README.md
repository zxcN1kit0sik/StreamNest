# StreamNest

StreamNest записывает прямые эфиры Twitch и скачивает видео и клипы. Сохранённые каналы и история доступны на одном компьютере без регистрации в приложении.

## Быстрый запуск на Windows x64

Скачайте **StreamNest.exe** из раздела **Releases** и запустите двойным щелчком. Python, интерфейс, yt-dlp и FFmpeg уже внутри. При первом запуске распаковка во временную папку может занять несколько секунд. Обновить встроенные компоненты можно заменой EXE на новую версию. Каналы и история сохранятся.

![Пример окна StreamNest с тестовой очередью](preview.png)

## Как пользоваться

1. Вставьте ссылку, перетащите её из браузера или введите имя канала. Для прошедшего эфира нужна ссылка на сохранённое видео вида `https://www.twitch.tv/videos/123456789`.
2. Выберите качество. Например, 720p ограничивает разрешение сверху. Если подходящего варианта нет, выберите «Лучшее качество».
3. Нажмите **Записать** для канала в эфире или **Скачать** для видео и клипа. «С начала эфира» работает, когда Twitch предоставляет доступ к началу через архив текущей трансляции. Если этого варианта нет, выберите «С текущего момента».
4. Чтобы добавить несколько задач, нажмите **В очередь**, затем **Запустить очередь**. Задачи выполняются по одной. Следующая начнётся после окончания или остановки предыдущей. При выходе очередь сбрасывается.
5. Кнопка **Стоп** завершает текущую запись эфира в MKV. Дождитесь статуса «Готово». При прерывании загрузки обычного видео может остаться частичный файл `.part`. Повторный запуск использует текущие настройки.

По умолчанию файлы попадают в `%USERPROFILE%\Videos\Twitch`. Нажмите значок карандаша внизу окна, чтобы выбрать другую папку. В истории можно открыть сохранённый файл, перейти в его папку или снова вставить ссылку. Удаление задачи из очереди и очистка истории не удаляют видео с диска.

## Каналы и настройки

Программа автоматически запоминает каналы при добавлении в очередь. Это можно отключить в настройках. Звёздочка возле ссылки позволяет вручную сохранить канал, видео или клип под любым названием. Чтобы отредактировать закладку, скопировать ссылку или начать запись, откройте меню «…» рядом с названием. Когда в списке больше пяти записей, появляется поиск.

Настройки, закладки и последние 100 успешных загрузок хранятся в `%APPDATA%\TwitchStreamDownloader\settings.json`. Программа читает настройки предыдущей версии. Журнал доступен в пределах текущего сеанса.

Для видео, к которым у вас есть доступ после входа, можно подключить собственный файл `cookies.txt` формата Netscape. Указывайте его только при необходимости. Не отправляйте этот файл другим людям. В настройках сохраняется только путь к нему. Скачивайте контент, который вам разрешено сохранять.

## Сочетания клавиш

| Клавиши | Действие |
| --- | --- |
| Ctrl+L | Перейти к полю ссылки |
| Ctrl+V | Вставить текст в активное поле |
| Enter | Начать загрузку из поля ссылки |
| Ctrl+Enter | Добавить в очередь |
| Ctrl+O | Открыть папку загрузок |
| Ctrl+, | Открыть настройки |

## Запуск из исходников

Понадобятся Python 3.10 или новее, PySide6 Essentials, yt-dlp и FFmpeg. На проверенном компьютере с Windows использовались Python 3.11, PySide6 6.12 и yt-dlp 2026.10.21.

1. Установите [Python для Windows](https://www.python.org/downloads/windows/) и добавьте его в PATH.
2. Откройте терминал в папке программы и выполните `python -m pip install --upgrade -r requirements.txt`.
3. Установите [FFmpeg](https://ffmpeg.org/download.html) и добавьте каталог с `ffmpeg.exe` в PATH. Он нужен для записи эфиров. После изменения PATH перезапустите программу.
4. Запустите `run_twitch_downloader.bat` или выполните `python -B twitch_downloader.py`. Проверить наличие yt-dlp и FFmpeg можно в окне «Настройки».

Если Twitch изменил формат ссылок или выдачу видео, обновите yt-dlp командой `python -m pip install --upgrade yt-dlp`. При ошибке откройте «Журнал» и проверьте сообщение загрузчика.

## Сборка в один EXE

Для сборки на Windows x64 используйте 64-разрядный Python 3.11 и PowerShell в корне репозитория.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install PySide6-Essentials==6.12.0 PyInstaller==6.22.3
.\.venv\Scripts\python.exe build_windows.py
```

Сценарий скачивает архив yt-dlp 2026.12.12 и пакет imageio-ffmpeg 0.8.2 с FFmpeg 9.0.2, сверяет SHA-256, создаёт `dist\StreamNest.exe` и проверяет запуск. Повторить проверку без подключения к Twitch можно командой

```powershell
Start-Process -FilePath .\dist\StreamNest.exe -ArgumentList '--self-test' -WindowStyle Hidden -Wait -PassThru | Select-Object ExitCode
```

Код 0 означает, что окно открылось, тестовая задача добавилась в очередь, FFmpeg запустился и yt-dlp распознал модуль Twitch. Проверка использует временные настройки и не скачивает видео.

[Сведения о сторонних компонентах](licenses/NOTICE.md)

<details>
<summary>Иллюстрация интерфейса</summary>

Панорама [sunset.png](sunset.png) создана встроенным инструментом ImageGen. При отсутствии файла останется однотонный тёмный фон.

Запрос для генерации

```text
Use case: illustration-story
Asset type: ultrawide cinematic background illustration, edge to edge, for the top banner of a polished desktop app for recording livestreams. Artwork only.
Wide 3:1 panoramic landscape. A huge glowing peach apricot round sunset centered at 69% of the image width and 43% of its height behind layers of hazy lilac, electric violet and indigo pine-covered mountains. On the right at 83% width a lone iconic silhouetted radio broadcast mast on an outcrop, with two tiny blinking rose lights, fine guy wires, a tiny hut, and tall foreground pines. The bright sunset and narrow luminous winding river in the valley lead the eye through the layered hills. The left third is very dark muted blueberry-black with only a few stars fading into distant ridges. Beautiful atmospheric scattered narrow lavender and coral wispy clouds, a couple of slender shooting stars in the dark indigo sky. All important elements visible across the middle horizontal band. Bold crisp stylized landscape illustration like an award winning indie adventure game's loading screen, graphic screenprint silhouette shapes with painterly light, rich depth, subtle grain, serene twilight. Limited vibrant violet lavender navy palette with a small luminous peach-pink sun. Avoid photorealism, city, people, screens, letters, text, frames, logos, watermarks or any UI elements.
```

</details>
