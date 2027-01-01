# Tunebox

Плеер для Linux Android & Windows: библиотека, конвертация osu! карт, SoundCloud и Spotify.

## Установка

Архив скачивается с сайта Tunebox, адрес сайта уже внутри.

- Windows 10/11: распакуйте zip и запустите `install.bat`. Python поставится сам, если его нет.
- Linux: `tar xzf tunebox-linux.tar.gz && cd tunebox && ./install.sh` (нужен Python 3.10+).

Папку после установки не перемещайте (или запустите установку ещё раз).

## Общие плейлисты

Создайте аккаунт на вкладке «Общие», создайте плейлист и отправьте ссылку другу.
Передаются только названия и ссылки: треки SoundCloud каждый скачивает себе,
Spotify играет из Spotify (нужен Premium), osu! карту нужно импортировать самому.

## Сайт (сервер)

`Dockerfile` запускает сайт. Нужна переменная `DATABASE_URL` (PostgreSQL).
Локально: `uv run --extra cloud gunicorn 'tunebox.cloud:wsgi()'` (без базы использует SQLite).

## Что где

- Библиотека: `~/.local/share/tunebox` (на Windows `%USERPROFILE%\.local\share\tunebox`) (mp3 и обложки).
- osu!: перетащите `.osz` в окно или укажите папку `Songs` (osu!stable).
  Из osu!lazer карты сначала экспортируются в `.osz`.
- SoundCloud: ссылка или поиск; скачиваются только открытые треки.
  Соблюдайте права авторов и правила SoundCloud.
- Spotify: нужен Premium и свой Client ID, инструкция на вкладке Spotify.
  Треки играют из Spotify и не скачиваются. Нужен браузер с Widevine
  (Chrome, Brave, Edge или Firefox с включённым DRM).
- Если SoundCloud перестал качаться: `.venv/bin/pip install -U yt-dlp`.

## Тесты

```bash
uv run --extra cloud pytest
```


## Веб-плеер на Railway

После деплоя откройте `https://ВАШ-ДОМЕН/player` или нажмите «Открыть веб-плеер» на главной странице. Веб-версия поддерживает Spotify через официальный Web Playback SDK (нужен Spotify Premium и Client ID приложения) и публичные ссылки SoundCloud через официальный встроенный плеер. Общие плейлисты используют те же аккаунты и API, что и облачный сайт.

Для Spotify в настройках приложения Spotify Developer Dashboard добавьте Redirect URI `https://ВАШ-ДОМЕН/callback`. Client ID вводится каждым пользователем в своём браузере; Client Secret не нужен и не должен публиковаться.

## Android / PWA
Веб-плеер поддерживает установку на Android как PWA из Chrome. Исходный проект Android WebView находится в `android-app/`; инструкции по сборке APK — в `android-app/README.md`.
