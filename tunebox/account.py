"""Связь плеера с сайтом Tunebox. Токен хранится на этом компьютере, браузер его не видит."""

import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

from flask import Blueprint, jsonify, request


def cloud_url() -> str:
    """Адрес сайта: из переменной окружения или из скачанного архива."""
    bundled = Path(__file__).with_name("cloud_url.txt")
    url = os.environ.get("TUNEBOX_CLOUD") or (bundled.read_text().strip() if bundled.exists() else "")
    return url.rstrip("/")


def account_routes(data_dir: Path, url: str) -> Blueprint:
    routes = Blueprint("account", __name__)
    store = data_dir / "account.json"

    def load() -> dict:
        saved = json.loads(store.read_text()) if store.exists() else {}
        # токен от другого сайта туда не отправляем
        return saved if saved.get("url") == url else {}

    def remote(method: str, path: str, payload=None):
        """Возвращает (статус, ответ) сайта."""
        if not url:
            return 503, {"error": "Адрес сайта не задан: скачайте плеер с сайта Tunebox"}
        headers = {"Content-Type": "application/json"}
        if token := load().get("token"):
            headers["Authorization"] = f"Bearer {token}"
        data = None if payload is None else json.dumps(payload).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(
                    url + path, data=data, headers=headers, method=method), timeout=20) as response:
                body = response.read()
                return response.status, json.loads(body) if body else None
        except urllib.error.HTTPError as error:
            try:
                return error.code, json.loads(error.read())
            except ValueError:
                return error.code, {"error": f"Сайт ответил ошибкой {error.code}"}
        except (urllib.error.URLError, TimeoutError, ValueError):
            return 502, {"error": "Нет связи с сайтом Tunebox"}

    def answer(status, body):
        return ("", 204) if status == 204 else (jsonify(body), status)

    @routes.get("/api/account")
    def account():
        return jsonify(username=load().get("username"), site=url)

    @routes.post("/api/account/<any(login, register):action>")
    def sign_in(action):
        status, body = remote("POST", f"/api/{action}", request.get_json())
        if status != 200:
            return answer(status, body)
        data_dir.mkdir(parents=True, exist_ok=True)
        store.touch(mode=0o600)
        store.write_text(json.dumps({**body, "url": url}))
        return jsonify(username=body["username"])

    @routes.post("/api/account/logout")
    def sign_out():
        remote("POST", "/api/logout", {})
        store.unlink(missing_ok=True)
        return "", 204

    @routes.route("/api/shared", methods=["GET", "POST"])
    def shared():
        return answer(*remote(request.method, "/api/playlists", request.get_json(silent=True)))

    @routes.delete("/api/shared/<int:playlist_id>")
    def leave(playlist_id):
        return answer(*remote("DELETE", f"/api/playlists/{playlist_id}"))

    @routes.post("/api/shared/<int:playlist_id>/items")
    def add(playlist_id):
        return answer(*remote("POST", f"/api/playlists/{playlist_id}/items", request.get_json()))

    @routes.delete("/api/shared/<int:playlist_id>/items/<int:item_id>")
    def remove(playlist_id, item_id):
        return answer(*remote("DELETE", f"/api/playlists/{playlist_id}/items/{item_id}"))

    @routes.post("/api/shared/join")
    def join():
        link = str(request.get_json().get("link", "")).strip()
        code = re.search(r"(?:/join/|^)([\w-]{16,32})/?$", link)
        if not code:
            return jsonify(error="Вставьте ссылку-приглашение"), 400
        return answer(*remote("POST", f"/api/invites/{code[1]}/join", {}))

    return routes
