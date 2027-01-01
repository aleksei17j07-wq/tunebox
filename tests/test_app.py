import io
import subprocess
import zipfile

import pytest

from tunebox.library import Library
from tunebox.server import create_app


@pytest.fixture
def client(tmp_path):
    return create_app(tmp_path / "data").test_client()


def make_osz(tmp_path, audio_name="Audio.ogg"):
    audio = tmp_path / "a.ogg"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=duration=2",
                    "-c:a", "libvorbis", str(audio)], check=True)
    osu = ("osu file format v14\n[General]\nAudioFilename: audio.ogg\n[Metadata]\n"
           "Title:Test\nTitleUnicode:Тест\nArtist:Someone\n[Events]\n[HitObjects]\n")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.write(audio, audio_name)
        z.writestr("easy.osu", osu)
        z.writestr("hard.osu", osu)
    return buffer.getvalue()


def upload(client, data):
    return client.post("/api/osu/upload", data={"file": (io.BytesIO(data), "m.osz")})


def test_osz_becomes_one_track_and_is_not_duplicated(client, tmp_path):
    data = make_osz(tmp_path)
    assert upload(client, data).json == {"added": 1}
    assert upload(client, data).json == {"added": 0}
    [track] = client.get("/api/tracks").json
    assert (track["title"], track["artist"]) == ("Тест", "Someone")

    part = client.get(f"/audio/{track['file']}", headers={"Range": "bytes=0-99"})
    assert part.status_code == 206 and len(part.data) == 100

    assert client.delete(f"/api/tracks/{track['id']}").status_code == 204
    assert client.get("/api/tracks").json == []


def test_broken_osz(client):
    assert upload(client, b"nope").status_code == 400


def test_foreign_sites_and_hosts_are_refused(client):
    evil = {"Origin": "https://evil.example"}
    assert client.post("/api/osu/scan", json={"path": "/"}, headers=evil).status_code == 403
    assert client.get("/api/tracks", headers={"Host": "evil.example"}).status_code == 403


def test_playlist_reimport_updates_instead_of_copying(tmp_path):
    library = Library(tmp_path)
    library.save_playlist("url", "Mix", ["a", "a", "b"])
    library.save_playlist("url", "Mix 2", ["b"])
    [playlist] = Library(tmp_path).playlists()
    assert (playlist["name"], playlist["tracks"]) == ("Mix 2", ["b"])


def test_only_soundcloud_links(client):
    response = client.post("/api/soundcloud/add", json={"url": "http://127.0.0.1/x"})
    assert response.status_code == 400
