"""Локальная библиотека: аудиофайлы, обложки и library.json."""

import json
import os
import shutil
import threading
import uuid
from pathlib import Path


class Library:
    def __init__(self, root: Path):
        self.root = root
        self.audio = root / "audio"
        self.covers = root / "covers"
        self.index = root / "library.json"
        self.audio.mkdir(parents=True, exist_ok=True)
        self.covers.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.tracks = json.loads(self.index.read_text("utf-8")) if self.index.exists() else []

    def _save(self):
        tmp = self.index.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.tracks, ensure_ascii=False, indent=1), "utf-8")
        os.replace(tmp, self.index)

    def all(self):
        with self.lock:
            return list(self.tracks)

    def get(self, track_id):
        with self.lock:
            return next((t for t in self.tracks if t["id"] == track_id), None)

    def has_key(self, key):
        """key отличает уже добавленный трек, чтобы не плодить копии."""
        with self.lock:
            return any(t.get("key") == key for t in self.tracks)

    def add(self, src: Path, *, title, artist, source, key, cover: Path | None = None):
        """Переносит готовый аудиофайл (и обложку) в библиотеку."""
        with self.lock:
            if self.has_key(key):
                return None
            track_id = uuid.uuid4().hex
            name = track_id + src.suffix.lower()
            shutil.move(src, self.audio / name)
            cover_name = None
            if cover and cover.is_file():
                cover_name = track_id + cover.suffix.lower()
                shutil.copyfile(cover, self.covers / cover_name)
            track = {
                "id": track_id,
                "title": title,
                "artist": artist,
                "source": source,
                "key": key,
                "file": name,
                "cover": cover_name,
            }
            self.tracks.append(track)
            self._save()
            return track

    def remove(self, track_id):
        with self.lock:
            track = self.get(track_id)
            if not track:
                return False
            (self.audio / track["file"]).unlink(missing_ok=True)
            if track["cover"]:
                (self.covers / track["cover"]).unlink(missing_ok=True)
            self.tracks.remove(track)
            self._save()
            return True
