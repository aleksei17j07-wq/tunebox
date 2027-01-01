import io
import os
import tarfile
import threading
import uuid
import zipfile

import pytest
from werkzeug.serving import make_server

from tunebox.cloud import create_cloud
from tunebox.server import create_app


@pytest.fixture
def cloud(tmp_path):
    # TEST_DATABASE_URL позволяет прогнать те же тесты на PostgreSQL
    return create_cloud(os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path}/c.db")


def register(client, name):
    token = client.post("/api/register", json={"username": name, "password": "long-password"}).json["token"]
    return {"Authorization": f"Bearer {token}"}


def test_two_people_share_a_playlist_by_link(cloud):
    client = cloud.test_client()
    suffix = uuid.uuid4().hex[:8]
    anna, boris = register(client, f"anna_{suffix}"), register(client, f"boris_{suffix}")
    playlist = client.post("/api/playlists", json={"name": "Наш"}, headers=anna).json["id"]
    url = f"/api/playlists/{playlist}/items"
    track = {"source": "spotify", "ref": "spotify:track:abc123", "title": "T", "artist": "A"}

    assert client.post(url, json=track, headers=boris).status_code == 404  # ещё не участник
    code = client.get("/api/playlists", headers=anna).json[0]["invite_url"].rsplit("/", 1)[1]
    assert client.post(f"/api/invites/{code}/join", headers=boris).status_code == 200
    assert client.post(url, json=track, headers=boris).status_code == 204
    assert client.post(url, json=track, headers=anna).status_code == 409
    bad = {**track, "source": "soundcloud", "ref": "https://evil.example/x"}
    assert client.post(url, json=bad, headers=anna).status_code == 400
    [seen] = client.get("/api/playlists", headers=anna).json
    assert seen["items"][0]["added_by"] == f"boris_{suffix}"

    # участник только выходит, владелец удаляет у всех
    client.delete(f"/api/playlists/{playlist}", headers=boris)
    assert len(client.get("/api/playlists", headers=anna).json) == 1
    assert client.delete(f"/api/playlists/{playlist}", headers=anna).status_code == 204
    assert client.get(f"/api/invites/{code}").status_code == 404


def test_passwords_are_checked(cloud):
    client = cloud.test_client()
    name = f"u_{uuid.uuid4().hex[:8]}"
    register(client, name)
    wrong = {"username": name, "password": "wrong-password"}
    assert client.post("/api/login", json=wrong).status_code == 401
    assert client.get("/api/playlists").status_code == 401
    codes = [client.post("/api/login", json=wrong).status_code for _ in range(10)]
    assert codes[-1] == 429


def test_archives_carry_the_site_address(cloud):
    client = cloud.test_client()
    windows = zipfile.ZipFile(io.BytesIO(client.get("/download/windows").data))
    assert windows.read("tunebox/tunebox/cloud_url.txt") == b"http://localhost"
    assert b"\r\n" in windows.read("tunebox/install.bat")
    linux = tarfile.open(fileobj=io.BytesIO(client.get("/download/linux").data))
    assert linux.getmember("tunebox/install.sh").mode == 0o755


def test_player_signs_in_through_the_site(cloud, tmp_path):
    server = make_server("127.0.0.1", 0, cloud, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        player = create_app(tmp_path / "data", site=f"http://127.0.0.1:{server.port}").test_client()
        account = {"username": f"p_{uuid.uuid4().hex[:8]}", "password": "long-password"}
        assert player.post("/api/account/register", json=account).status_code == 200
        assert player.post("/api/shared", json={"name": "Mix"}).status_code == 200
        [playlist] = player.get("/api/shared").json
        assert player.post("/api/shared/join", json={"link": playlist["invite_url"]}).status_code == 200
        assert player.post("/api/account/logout").status_code == 204
        assert player.get("/api/shared").status_code == 401
    finally:
        server.shutdown()
