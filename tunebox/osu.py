"""Превращает osu! карты (.osz или папки из Songs) в треки с тегами и обложкой."""

import hashlib
import subprocess
import tempfile
import zipfile
from pathlib import Path

from .ffmpeg import ffmpeg_path
from .library import Library

MAX_UNPACKED = 600 * 1024 * 1024
AUDIO_EXT = {".mp3", ".ogg", ".wav", ".flac", ".m4a"}
IMAGE_EXT = {".jpg", ".jpeg", ".png"}


def parse_osu(text: str) -> dict:
    """Берёт из .osu файла имя аудио, название, автора и фон."""
    info, section = {}, ""
    wanted = {
        "General": {"AudioFilename"},
        "Metadata": {"Title", "TitleUnicode", "Artist", "ArtistUnicode"},
    }
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            if section == "HitObjects":
                break
        elif section == "Events":
            parts = line.split(",")
            if len(parts) >= 3 and parts[0] == "0" and "background" not in info:
                info["background"] = parts[2].strip().strip('"')
        elif ":" in line:
            key, value = line.split(":", 1)
            if key.strip() in wanted.get(section, ()):
                info[key.strip()] = value.strip()
    return info


def find_file(folder: Path, name: str | None) -> Path | None:
    """Ищет файл без учёта регистра (карты делают на Windows) и только внутри folder."""
    if not name:
        return None
    current = folder
    for part in name.replace("\\", "/").split("/"):
        if part in ("", ".", "..") or not current.is_dir():
            return None
        current = next((p for p in current.iterdir() if p.name.lower() == part.lower()), None)
        if current is None:
            return None
    if current.is_symlink() or not current.resolve().is_relative_to(folder.resolve()):
        return None
    return current if current.is_file() else None


def to_mp3(src: Path, dst: Path, title: str, artist: str):
    # mp3 копируется без перекодирования, остальное кодируется в VBR ~190 kbps
    codec = ["-c:a", "copy"] if src.suffix.lower() == ".mp3" else ["-c:a", "libmp3lame", "-q:a", "2"]
    subprocess.run(
        [ffmpeg_path(), "-nostdin", "-v", "error", "-y", "-i", str(src), "-vn", "-map", "0:a:0",
         *codec, "-metadata", f"title={title}", "-metadata", f"artist={artist}", str(dst)],
        check=True, capture_output=True, timeout=300,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def import_folder(folder: Path, library: Library) -> list[dict]:
    """Одна папка карты. Сложности с общим аудио дают один трек."""
    added, seen = [], set()
    for osu_file in sorted(folder.glob("*.osu")):
        info = parse_osu(osu_file.read_text("utf-8-sig", errors="replace"))
        audio = find_file(folder, info.get("AudioFilename"))
        if not audio or audio in seen or audio.suffix.lower() not in AUDIO_EXT:
            continue
        seen.add(audio)
        key = "osu:" + hashlib.sha1(audio.read_bytes()).hexdigest()
        if library.has_key(key):
            continue
        title = info.get("TitleUnicode") or info.get("Title") or folder.name
        artist = info.get("ArtistUnicode") or info.get("Artist") or "Неизвестный исполнитель"
        cover = find_file(folder, info.get("background"))
        if cover and cover.suffix.lower() not in IMAGE_EXT:
            cover = None
        with tempfile.TemporaryDirectory() as tmp:
            mp3 = Path(tmp) / "track.mp3"
            try:
                to_mp3(audio, mp3, title, artist)
            except subprocess.CalledProcessError:
                continue  # битое аудио: остальные треки карты всё равно берём
            track = library.add(mp3, title=title, artist=artist, source="osu", key=key, cover=cover)
        if track:
            added.append(track)
    return added


def import_osz(path: Path, library: Library) -> list[dict]:
    with zipfile.ZipFile(path) as archive, tempfile.TemporaryDirectory() as tmp:
        if sum(i.file_size for i in archive.infolist()) > MAX_UNPACKED:
            raise ValueError("Карта слишком большая после распаковки")
        archive.extractall(tmp)  # zipfile сам отбрасывает ".." и абсолютные пути
        return import_folder(Path(tmp), library)
