"""Поиск и загрузка открытых треков SoundCloud через yt-dlp."""

import re
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp

from .ffmpeg import ffmpeg_path
from .library import Library

HOSTS = {"soundcloud.com", "www.soundcloud.com", "m.soundcloud.com", "on.soundcloud.com"}


def is_soundcloud_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme == "https" and parsed.hostname in HOSTS


def search(query: str) -> list[dict]:
    with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "extract_flat": True}) as ydl:
        result = ydl.extract_info(f"scsearch10:{query}", download=False)
    return [
        {
            "title": e.get("title"),
            "artist": e.get("uploader"),
            "url": e.get("webpage_url") or e.get("url"),
            "duration": e.get("duration"),
        }
        for e in result.get("entries", [])
        if e
    ]


def profile_name(value: str) -> str | None:
    """Принимает ник или ссылку на профиль."""
    value = value.strip().rstrip("/")
    if is_soundcloud_url(value):
        value = urlparse(value).path.strip("/").split("/")[0]
    return value if re.fullmatch(r"[\w-]+", value) else None


def profile_playlists(name: str) -> list[dict]:
    """Лайки и открытые плейлисты профиля. Вход в аккаунт не нужен."""
    base = f"https://soundcloud.com/{name}"
    options = {"quiet": True, "no_warnings": True, "extract_flat": True}
    with yt_dlp.YoutubeDL(options) as ydl:
        sets = ydl.extract_info(f"{base}/sets", download=False)
    return [{"title": "Лайки", "url": f"{base}/likes"}] + [
        {"title": e.get("title") or e["url"].rsplit("/", 1)[-1], "url": e["url"]}
        for e in sets.get("entries", [])
        if e
    ]


def download(url: str, library: Library, progress) -> tuple[int, int]:
    """Скачивает трек или плейлист. Возвращает (добавлено, пропущено из-за ошибок).

    Плейлист и лайки сохраняются в библиотеке как плейлист.
    """
    base = {"quiet": True, "no_warnings": True, "noprogress": True}
    with yt_dlp.YoutubeDL({**base, "extract_flat": "in_playlist"}) as ydl:
        info = ydl.extract_info(url, download=False)
    is_list = "entries" in info
    # в лайках попадаются целые плейлисты, берём только треки
    entries = [e for e in info["entries"] if e and "/sets/" not in e["url"]] if is_list else [{"url": url}]

    added = failed = 0
    track_ids = []
    for number, entry in enumerate(entries, 1):
        track_url = entry["url"]
        progress(f"Загружаю {number} из {len(entries)}")
        known = entry.get("id") and library.find_key(f"sc:{entry['id']}")
        if known:
            track_ids.append(known["id"])
            continue
        with tempfile.TemporaryDirectory() as tmp:
            options = {
                **base,
                "noplaylist": True,
                # preview-форматы — это 30-секундные обрывки платных треков
                "format": "bestaudio[format_id!*=preview]",
                "outtmpl": f"{tmp}/audio.%(ext)s",
                "writethumbnail": True,
                "ffmpeg_location": ffmpeg_path(),
                "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}],
            }
            try:
                with yt_dlp.YoutubeDL(options) as ydl:
                    meta = ydl.extract_info(track_url, download=True)
                mp3 = Path(tmp) / "audio.mp3"
                cover = next((p for p in Path(tmp).iterdir() if p.suffix in (".jpg", ".png")), None)
                key = f"sc:{meta['id']}"
                track = library.add(
                    mp3,
                    title=meta.get("title") or "Без названия",
                    artist=meta.get("uploader") or "SoundCloud",
                    source="soundcloud",
                    key=key,
                    cover=cover,
                    url=meta.get("webpage_url"),
                )
                if track:
                    added += 1
                track_ids.append((track or library.find_key(key))["id"])
            except (yt_dlp.utils.DownloadError, OSError):
                failed += 1
    if is_list and track_ids:
        library.save_playlist(url, info.get("title") or "SoundCloud", track_ids)
    return added, failed
