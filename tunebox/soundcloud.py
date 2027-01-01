"""Поиск и загрузка открытых треков SoundCloud через yt-dlp."""

import tempfile
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp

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


def download(url: str, library: Library, progress) -> tuple[int, int]:
    """Скачивает трек или плейлист. Возвращает (добавлено, пропущено из-за ошибок)."""
    base = {"quiet": True, "no_warnings": True, "noprogress": True}
    with yt_dlp.YoutubeDL({**base, "extract_flat": "in_playlist"}) as ydl:
        info = ydl.extract_info(url, download=False)
    urls = [e["url"] for e in info["entries"] if e] if "entries" in info else [url]

    added = failed = 0
    for number, track_url in enumerate(urls, 1):
        progress(f"Загружаю {number} из {len(urls)}")
        with tempfile.TemporaryDirectory() as tmp:
            options = {
                **base,
                "noplaylist": True,
                # preview-форматы — это 30-секундные обрывки платных треков
                "format": "bestaudio[format_id!*=preview]",
                "outtmpl": f"{tmp}/audio.%(ext)s",
                "writethumbnail": True,
                "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}],
            }
            try:
                with yt_dlp.YoutubeDL(options) as ydl:
                    meta = ydl.extract_info(track_url, download=True)
                mp3 = Path(tmp) / "audio.mp3"
                cover = next((p for p in Path(tmp).iterdir() if p.suffix in (".jpg", ".png")), None)
                if library.add(
                    mp3,
                    title=meta.get("title") or "Без названия",
                    artist=meta.get("uploader") or "SoundCloud",
                    source="soundcloud",
                    key=f"sc:{meta['id']}",
                    cover=cover,
                ):
                    added += 1
            except (yt_dlp.utils.DownloadError, OSError):
                failed += 1
    return added, failed
