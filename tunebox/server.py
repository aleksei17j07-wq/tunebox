"""HTTP-сервер плеера. По умолчанию слушает только этот компьютер."""

import argparse
import os
import subprocess
import sys
import tempfile
import threading
import urllib.request
import uuid
import webbrowser
import zipfile
from pathlib import Path
from urllib.parse import urlparse

from flask import Flask, abort, jsonify, request, send_from_directory

from . import osu, soundcloud
from .account import account_routes, cloud_url
from .library import Library

STATIC = Path(__file__).parent / "static"


def default_data_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share"
    return Path(os.environ.get("TUNEBOX_DATA") or Path(base) / "tunebox")


def default_songs_dirs() -> list[Path]:
    """Где обычно лежит папка Songs у osu!stable под Wine."""
    home = Path.home()
    candidates = [
        Path(os.environ.get("LOCALAPPDATA") or home) / "osu!/Songs",
        home / ".local/share/osu-wine/osu!/Songs",
        home / ".local/share/osuconfig/osu!/Songs",
        home / "osu!/Songs",
        *home.glob(".wine/drive_c/users/*/AppData/Local/osu!/Songs"),
    ]
    return [p for p in candidates if p.is_dir()]


def create_app(data_dir: Path | None = None, site: str | None = None) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 300 * 1024 * 1024
    data_dir = data_dir or default_data_dir()
    library = Library(data_dir)
    app.register_blueprint(account_routes(data_dir, cloud_url() if site is None else site))
    jobs: dict[str, dict] = {}
    allowed_hosts = {"127.0.0.1", "localhost"}

    @app.before_request
    def guard():
        # защита от чужих сайтов: они не должны управлять локальным плеером
        if request.host.split(":")[0] not in allowed_hosts:
            abort(403)
        origin = request.headers.get("Origin")
        if request.method != "GET" and origin and urlparse(origin).netloc != request.host:
            abort(403)

    def start_job(work):
        job_id = uuid.uuid4().hex
        job = jobs[job_id] = {"state": "running", "message": "Начинаю"}

        def run():
            try:
                job.update(state="done", message=work(lambda m: job.update(message=m)))
            except Exception as error:  # ошибка уходит в интерфейс
                app.logger.exception("job failed")
                job.update(state="error", message=str(error)[:300])

        threading.Thread(target=run, daemon=True).start()
        return jsonify(job=job_id)

    @app.get("/")
    @app.get("/callback")
    def index():
        return send_from_directory(STATIC, "index.html")

    @app.get("/static/<path:name>")
    def static_file(name):
        return send_from_directory(STATIC, name)

    @app.get("/api/info")
    def info():
        return jsonify(songs_dirs=[str(p) for p in default_songs_dirs()])

    @app.get("/api/tracks")
    def tracks():
        return jsonify(library.all())

    @app.delete("/api/tracks/<track_id>")
    def delete_track(track_id):
        if not library.remove(track_id):
            abort(404)
        return "", 204

    @app.get("/api/playlists")
    def playlists():
        return jsonify(library.playlists())

    @app.delete("/api/playlists/<playlist_id>")
    def delete_playlist(playlist_id):
        if not library.remove_playlist(playlist_id):
            abort(404)
        return "", 204

    @app.get("/api/soundcloud/profile")
    def sc_profile():
        name = soundcloud.profile_name(request.args.get("name", ""))
        if not name:
            return jsonify(error="Введите ник или ссылку на профиль SoundCloud"), 400
        try:
            return jsonify(soundcloud.profile_playlists(name))
        except Exception as error:
            return jsonify(error=f"Не удалось открыть профиль: {error}"[:300]), 502

    @app.get("/audio/<name>")
    def audio(name):
        return send_from_directory(library.audio, name, conditional=True)

    @app.get("/covers/<name>")
    def cover(name):
        return send_from_directory(library.covers, name)

    @app.post("/api/osu/upload")
    def upload():
        file = request.files.get("file")
        if not file or not file.filename.lower().endswith(".osz"):
            return jsonify(error="Нужен файл .osz"), 400
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "map.osz"
            file.save(path)
            try:
                added = osu.import_osz(path, library)
            except (zipfile.BadZipFile, ValueError) as error:
                return jsonify(error=f"Не удалось открыть карту: {error}"), 400
        return jsonify(added=len(added))

    @app.post("/api/osu/scan")
    def scan():
        folder = Path((request.get_json().get("path") or "").strip()).expanduser()
        if not folder.is_absolute() or not folder.is_dir():
            return jsonify(error="Такой папки нет. Укажите полный путь к Songs"), 400

        def work(progress):
            maps = [p for p in folder.iterdir() if p.is_dir() or p.suffix.lower() == ".osz"]
            added = failed = 0
            for number, item in enumerate(maps, 1):
                progress(f"Карта {number} из {len(maps)}")
                try:
                    load = osu.import_folder if item.is_dir() else osu.import_osz
                    added += len(load(item, library))
                except Exception:
                    app.logger.exception("map failed: %s", item)
                    failed += 1
            return f"Добавлено треков: {added}" + (f", не открылось карт: {failed}" if failed else "")

        return start_job(work)

    @app.get("/api/soundcloud/search")
    def sc_search():
        query = request.args.get("q", "").strip()
        if not query:
            return jsonify([])
        try:
            return jsonify(soundcloud.search(query))
        except Exception as error:
            return jsonify(error=f"SoundCloud не ответил: {error}"[:300]), 502

    @app.post("/api/soundcloud/add")
    def sc_add():
        url = (request.get_json().get("url") or "").strip()
        if not soundcloud.is_soundcloud_url(url):
            return jsonify(error="Нужна ссылка вида https://soundcloud.com/..."), 400

        def work(progress):
            added, failed = soundcloud.download(url, library, progress)
            if failed and not added:
                raise RuntimeError("Не удалось скачать: трек платный, защищён или недоступен")
            return f"Добавлено треков: {added}" + (f", недоступно: {failed}" if failed else "")

        return start_job(work)

    @app.get("/api/jobs/<job_id>")
    def job(job_id):
        return jsonify(jobs.get(job_id) or abort(404))

    return app


def open_window(url: str):
    """Открывает плеер отдельным окном, если есть Edge или Chrome."""
    roots = [os.environ.get(v) for v in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA")]
    for root in filter(None, roots):
        for exe in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe"):
            if (Path(root) / exe).is_file():
                subprocess.Popen([str(Path(root) / exe), f"--app={url}"])
                return
    webbrowser.open(url)


def main():
    if sys.stderr is None:  # запуск без консоли через pythonw
        log = default_data_dir()
        log.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = open(log / "tunebox.log", "a", encoding="utf-8", buffering=1)
    parser = argparse.ArgumentParser(description="Tunebox")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true", help="открыть окно плеера")
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}"
    if args.open:
        try:
            urllib.request.urlopen(f"{url}/api/info", timeout=1)
            return open_window(url)  # уже запущен
        except OSError:
            threading.Timer(1, open_window, [url]).start()
    create_app().run("127.0.0.1", args.port, threaded=True)


if __name__ == "__main__":
    main()
