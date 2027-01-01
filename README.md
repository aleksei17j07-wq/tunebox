# Tunebox

Плеер для Linux: библиотека, конвертация osu! карт, SoundCloud и Spotify.

## Установка

```bash
tar xzf tunebox.tar.gz && cd tunebox
./install.sh
```

Нужны Python 3.10+ и ffmpeg. Потом Tunebox появится в меню приложений.
Папку после установки не перемещайте (или запустите `install.sh` ещё раз).

## Что где

- Библиотека: `~/.local/share/tunebox` (mp3 и обложки).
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
uv run pytest
```
