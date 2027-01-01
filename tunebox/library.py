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
        self.lists_index = root / "playlists.json"
        self.lists = json.loads(self.lists_index.read_text("utf-8")) if self.lists_index.exists() else []

    def _save(self, path=None, data=None):
        path = path or self.index
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.tracks if data is None else data, ensure_ascii=False, indent=1), "utf-8")
        os.replace(tmp, path)

    def playlists(self):
        with self.lock:
            return [dict(p) for p in self.lists]

    def save_playlist(self, key, name, track_ids):
        """Повторный импорт того же плейлиста обновляет его, а не создаёт копию."""
        with self.lock:
            playlist = next((p for p in self.lists if p["key"] == key), None)
            if not playlist:
                playlist = {"id": uuid.uuid4().hex, "key": key}
                self.lists.append(playlist)
            playlist.update(name=name, tracks=list(dict.fromkeys(track_ids)))
            self._save(self.lists_index, self.lists)

    def remove_playlist(self, playlist_id):
        with self.lock:
            kept = [p for p in self.lists if p["id"] != playlist_id]
            if len(kept) == len(self.lists):
                return False
            self.lists = kept
            self._save(self.lists_index, self.lists)
            return True

    def all(self):
        with self.lock:
            return list(self.tracks)

    def get(self, track_id):
        with self.lock:
            return next((t for t in self.tracks if t["id"] == track_id), None)

    def find_key(self, key):
        """key отличает уже добавленный трек, чтобы не плодить копии."""
        with self.lock:
            return next((t for t in self.tracks if t.get("key") == key), None)

    def has_key(self, key):
        return self.find_key(key) is not None

    def add(self, src: Path, *, title, artist, source, key, cover: Path | None = None, url: str | None = None):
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
                "url": url,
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
