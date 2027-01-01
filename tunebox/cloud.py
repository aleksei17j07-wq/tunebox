"""Сайт Tunebox: аккаунты, общие плейлисты по ссылке и скачивание плеера.

Хранит только названия и ссылки на треки, сами аудиофайлы сюда не попадают.
"""

import hashlib
import io
import os
import re
import secrets
import tarfile
import time
import zipfile
from pathlib import Path

from flask import Flask, abort, g, jsonify, request, send_file, send_from_directory
from sqlalchemy import (Column, ForeignKey, Integer, MetaData, String, Table, UniqueConstraint,
                        create_engine, delete, event, func, insert, select)
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from .soundcloud import is_soundcloud_url

PACKAGE = Path(__file__).parent
ROOT = PACKAGE.parent
MAX_ITEMS = 2000
SESSION_SECONDS = 90 * 24 * 3600

meta = MetaData()
users = Table("users", meta,
              Column("id", Integer, primary_key=True),
              Column("username", String(32), unique=True, nullable=False),
              Column("password", String(256), nullable=False))
sessions = Table("sessions", meta,
                 Column("token_hash", String(64), primary_key=True),
                 Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
                 Column("expires", Integer, nullable=False))
playlists = Table("playlists", meta,
                  Column("id", Integer, primary_key=True),
                  Column("owner_id", ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
                  Column("name", String(100), nullable=False),
                  Column("invite", String(32), unique=True, nullable=False))
members = Table("members", meta,
                Column("playlist_id", ForeignKey("playlists.id", ondelete="CASCADE"), primary_key=True),
                Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True))
items = Table("items", meta,
              Column("id", Integer, primary_key=True),
              Column("playlist_id", ForeignKey("playlists.id", ondelete="CASCADE"), nullable=False),
              Column("source", String(16), nullable=False),
              Column("ref", String(300), nullable=False),
              Column("title", String(200), nullable=False),
              Column("artist", String(200), nullable=False),
              Column("added_by", String(32), nullable=False),
              UniqueConstraint("playlist_id", "ref"))


def valid_ref(source: str, ref: str) -> bool:
    if source == "spotify":
        return bool(re.fullmatch(r"spotify:track:[A-Za-z0-9]+", ref))
    if source == "soundcloud":
        return is_soundcloud_url(ref)
    return source == "osu" and bool(re.fullmatch(r"osu:[0-9a-f]{40}", ref))


def fail(status: int, message: str):
    response = jsonify(error=message)
    response.status_code = status
    abort(response)


def create_cloud(database_url: str, public_url: str | None = None) -> Flask:
    # Railway отдаёт postgresql://, а нам нужен драйвер psycopg 3
    database_url = re.sub(r"^postgres(ql)?://", "postgresql+psycopg://", database_url)
    engine = create_engine(database_url, pool_pre_ping=True)
    if engine.dialect.name == "sqlite":
        event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"))
    meta.create_all(engine)

    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024
    attempts: dict[str, list[float]] = {}
    dummy_hash = generate_password_hash("no such user")

    def body() -> dict:
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    def limit(key: str, maximum: int):
        """Не даёт перебирать пароли: maximum попыток за 10 минут."""
        now = time.time()
        recent = [t for t in attempts.get(key, []) if now - t < 600]
        if len(recent) >= maximum:
            fail(429, "Слишком много попыток, подождите 10 минут")
        attempts[key] = recent + [now]

    def bearer_hash() -> str:
        token = request.headers.get("Authorization", "").removeprefix("Bearer ")
        return hashlib.sha256(token.encode()).hexdigest()

    def user():
        with engine.connect() as db:
            row = db.execute(select(users.c.id, users.c.username).join(sessions).where(
                sessions.c.token_hash == bearer_hash(), sessions.c.expires > time.time())).first()
        if not row:
            fail(401, "Войдите в аккаунт")
        g.user = row
        return row

    def new_session(user_id: int, username: str):
        token = secrets.token_urlsafe(32)
        with engine.begin() as db:
            db.execute(insert(sessions).values(
                token_hash=hashlib.sha256(token.encode()).hexdigest(),
                user_id=user_id, expires=int(time.time()) + SESSION_SECONDS))
        return jsonify(token=token, username=username)

    def membership(db, playlist_id: int):
        row = db.execute(select(playlists).join(members).where(
            playlists.c.id == playlist_id, members.c.user_id == g.user.id)).first()
        if not row:
            fail(404, "Плейлист не найден")
        return row

    def site_url() -> str:
        return (public_url or request.host_url).rstrip("/")

    @app.post("/api/register")
    def register():
        limit(f"reg:{request.headers.get('X-Real-IP', request.remote_addr)}", 10)
        name = str(body().get("username", "")).strip().lower()
        password = str(body().get("password", ""))
        if not re.fullmatch(r"[a-z0-9_]{3,32}", name):
            fail(400, "Ник: 3–32 символа, латиница, цифры и _")
        if not 8 <= len(password) <= 200:
            fail(400, "Пароль должен быть не короче 8 символов")
        try:
            with engine.begin() as db:
                user_id = db.execute(insert(users).values(
                    username=name, password=generate_password_hash(password))).inserted_primary_key[0]
        except IntegrityError:
            fail(409, "Такой ник уже занят")
        return new_session(user_id, name)

    @app.post("/api/login")
    def login():
        name = str(body().get("username", "")).strip().lower()
        limit(f"login:{name}", 10)
        with engine.connect() as db:
            row = db.execute(select(users).where(users.c.username == name)).first()
        if not check_password_hash(row.password if row else dummy_hash, str(body().get("password", ""))) or not row:
            fail(401, "Неверный ник или пароль")
        return new_session(row.id, row.username)

    @app.post("/api/logout")
    def logout():
        with engine.begin() as db:
            db.execute(delete(sessions).where(sessions.c.token_hash == bearer_hash()))
        return "", 204

    @app.get("/api/playlists")
    def my_playlists():
        me = user()
        with engine.connect() as db:
            rows = db.execute(select(playlists).join(members).where(
                members.c.user_id == me.id).order_by(playlists.c.id)).all()
            result = []
            for p in rows:
                names = db.execute(select(users.c.username).join(members).where(
                    members.c.playlist_id == p.id).order_by(users.c.username)).scalars().all()
                tracks = db.execute(select(items).where(
                    items.c.playlist_id == p.id).order_by(items.c.id)).mappings().all()
                result.append({"id": p.id, "name": p.name, "owner": p.owner_id == me.id,
                               "members": names, "invite_url": f"{site_url()}/join/{p.invite}",
                               "items": [dict(t) for t in tracks]})
        return jsonify(result)

    @app.post("/api/playlists")
    def create_playlist():
        me = user()
        name = str(body().get("name", "")).strip()[:100]
        if not name:
            fail(400, "Введите название плейлиста")
        with engine.begin() as db:
            playlist_id = db.execute(insert(playlists).values(
                owner_id=me.id, name=name, invite=secrets.token_urlsafe(16))).inserted_primary_key[0]
            db.execute(insert(members).values(playlist_id=playlist_id, user_id=me.id))
        return jsonify(id=playlist_id)

    @app.delete("/api/playlists/<int:playlist_id>")
    def leave_playlist(playlist_id):
        """Владелец удаляет плейлист для всех, участник только выходит."""
        me = user()
        with engine.begin() as db:
            if membership(db, playlist_id).owner_id == me.id:
                db.execute(delete(playlists).where(playlists.c.id == playlist_id))
            else:
                db.execute(delete(members).where(
                    members.c.playlist_id == playlist_id, members.c.user_id == me.id))
        return "", 204

    @app.post("/api/playlists/<int:playlist_id>/items")
    def add_item(playlist_id):
        me = user()
        data = body()
        source, ref = str(data.get("source", "")), str(data.get("ref", ""))
        if len(ref) > 300 or not valid_ref(source, ref):
            fail(400, "Этот трек нельзя добавить в общий плейлист")
        try:
            with engine.begin() as db:
                membership(db, playlist_id)
                count = db.execute(select(func.count()).select_from(items).where(
                    items.c.playlist_id == playlist_id)).scalar()
                if count >= MAX_ITEMS:
                    fail(400, "Плейлист заполнен")
                db.execute(insert(items).values(
                    playlist_id=playlist_id, source=source, ref=ref, added_by=me.username,
                    title=str(data.get("title", ""))[:200] or "Без названия",
                    artist=str(data.get("artist", ""))[:200]))
        except IntegrityError:
            fail(409, "Этот трек уже в плейлисте")
        return "", 204

    @app.delete("/api/playlists/<int:playlist_id>/items/<int:item_id>")
    def remove_item(playlist_id, item_id):
        user()
        with engine.begin() as db:
            membership(db, playlist_id)
            db.execute(delete(items).where(items.c.id == item_id, items.c.playlist_id == playlist_id))
        return "", 204

    def invited(db, code: str):
        row = db.execute(select(playlists, users.c.username).join(
            users, users.c.id == playlists.c.owner_id).where(playlists.c.invite == code)).first()
        if not row:
            fail(404, "Ссылка не работает: плейлист удалён или адрес неполный")
        return row

    @app.get("/api/invites/<code>")
    def invite(code):
        with engine.connect() as db:
            row = invited(db, code)
            count = db.execute(select(func.count()).select_from(items).where(
                items.c.playlist_id == row.id)).scalar()
        return jsonify(name=row.name, owner=row.username, count=count)

    @app.post("/api/invites/<code>/join")
    def join(code):
        me = user()
        with engine.begin() as db:
            row = invited(db, code)
            already = db.execute(select(members).where(
                members.c.playlist_id == row.id, members.c.user_id == me.id)).first()
            if not already:
                db.execute(insert(members).values(playlist_id=row.id, user_id=me.id))
        return jsonify(id=row.id, name=row.name)

    # ---------- страницы и скачивание ----------
    @app.get("/player")
    @app.get("/callback")
    def web_player():
        response = send_from_directory(PACKAGE / "static", "web.html")
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/")
    @app.get("/join/<code>")
    def page(code=None):
        response = send_from_directory(PACKAGE / "site", "index.html")
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/sw.js")
    def service_worker():
        response = send_from_directory(PACKAGE / "static", "sw.js", mimetype="application/javascript")
        response.headers["Service-Worker-Allowed"] = "/"
        response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/static/<path:name>")
    def static_file(name):
        # Общие ресурсы плеера имеют приоритет; файлы сайта — fallback.
        folder = "static" if (PACKAGE / "static" / name).is_file() else "site"
        return send_from_directory(PACKAGE / folder, name)

    @app.get("/download/<system>")
    def download(system):
        if system not in ("linux", "windows"):
            abort(404)
        buffer = build_archive(system, site_url())
        name = "tunebox-linux.tar.gz" if system == "linux" else "tunebox-windows.zip"
        return send_file(buffer, as_attachment=True, download_name=name)

    return app


def build_archive(system: str, cloud_url: str) -> io.BytesIO:
    """Архив плеера. Адрес сайта кладётся внутрь, чтобы вход работал без настройки."""
    scripts = ["install.sh", "run.sh"] if system == "linux" else ["install.bat", "install.ps1"]
    files = {f"tunebox/{name}": (ROOT / name).read_bytes()
             for name in ["pyproject.toml", "README.md", *scripts]}
    for path in sorted(PACKAGE.rglob("*")):
        relative = path.relative_to(ROOT).as_posix()
        if path.is_file() and "__pycache__" not in relative and path.name != "cloud_url.txt":
            files[f"tunebox/{relative}"] = path.read_bytes()
    files["tunebox/tunebox/cloud_url.txt"] = cloud_url.encode()

    buffer = io.BytesIO()
    if system == "windows":
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, data in files.items():
                if name.endswith((".bat", ".ps1")):
                    data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
                archive.writestr(name, data)
    else:
        with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
            for name, data in files.items():
                info = tarfile.TarInfo(name)
                info.size, info.mtime = len(data), int(time.time())
                info.mode = 0o755 if name.endswith(".sh") else 0o644
                archive.addfile(info, io.BytesIO(data))
    buffer.seek(0)
    return buffer


def wsgi() -> Flask:
    """Точка входа для gunicorn."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        if os.environ.get("RAILWAY_SERVICE_ID"):
            raise RuntimeError("Задайте DATABASE_URL: без базы аккаунты пропадут при перезапуске")
        (ROOT / ".data").mkdir(exist_ok=True)
        url = f"sqlite:///{ROOT / '.data/cloud.db'}"
    domain = os.environ.get("TUNEBOX_PUBLIC_DOMAIN") or os.environ.get("RAILWAY_PUBLIC_DOMAIN")
    return create_cloud(url, f"https://{domain}" if domain else None)
