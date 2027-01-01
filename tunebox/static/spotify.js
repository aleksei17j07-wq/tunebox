// Spotify через официальные Web API и Web Playback SDK. Вход по PKCE, без секрета.
import { $, row, toast, clock } from "./util.js";

const SCOPES = "streaming user-read-email user-read-private user-read-playback-state user-modify-playback-state playlist-read-private user-library-read";
const redirectUri = `${location.origin}/callback`;
let player, deviceId, playList, share;
let report = () => {};
let finished = () => {};
let active = false;
let last = { position: 0, duration: 0, paused: true, at: 0 };
let level = 0.8;

const tokens = () => JSON.parse(localStorage.spotify || "null");

async function requestToken(params) {
  const response = await fetch("https://accounts.spotify.com/api/token", {
    method: "POST",
    body: new URLSearchParams({ client_id: localStorage.clientId, ...params }),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error_description || "Spotify не выдал токен");
  localStorage.spotify = JSON.stringify({
    access: data.access_token,
    refresh: data.refresh_token || params.refresh_token,
    expires: Date.now() + (data.expires_in - 60) * 1000,
  });
}

async function accessToken() {
  if (!tokens()) throw new Error("Сначала войдите в Spotify");
  if (Date.now() > tokens().expires) await requestToken({ grant_type: "refresh_token", refresh_token: tokens().refresh });
  return tokens().access;
}

async function call(path, options = {}) {
  const response = await fetch(`https://api.spotify.com/v1${path}`, {
    ...options,
    headers: { Authorization: `Bearer ${await accessToken()}` },
  });
  const text = await response.text();
  if (!response.ok) {
    let message = `Spotify: ошибка ${response.status}`;
    try { message = `Spotify: ${JSON.parse(text).error.message}`; } catch {}
    throw new Error(message);
  }
  try { return JSON.parse(text); } catch { return null; }
}

async function login(clientId) {
  localStorage.clientId = clientId;
  const random = () => btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(48)))).replace(/[+/=]/g, "");
  const verifier = random();
  const state = random();
  sessionStorage.verifier = verifier;
  sessionStorage.state = state;
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier));
  const challenge = btoa(String.fromCharCode(...new Uint8Array(hash))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  location.href = "https://accounts.spotify.com/authorize?" + new URLSearchParams({
    response_type: "code", client_id: clientId, scope: SCOPES, redirect_uri: redirectUri,
    state, code_challenge_method: "S256", code_challenge: challenge,
  });
}

const toTrack = (t) => ({
  id: `sp-${t.id}`, uri: t.uri, source: "spotify", title: t.name,
  artist: (t.artists || []).map((a) => a.name).join(", "),
  art: t.album?.images?.at(-1)?.url, duration: t.duration_ms / 1000,
});

function showTracks(items) {
  const tracks = items.filter((t) => t?.uri?.startsWith("spotify:track:")).map(toTrack);
  $("#spResults").replaceChildren(...tracks.map((t, i) => row(t, {
    tag: clock(t.duration), onPlay: () => playList(tracks, i),
    button: ["＋", "В общий плейлист", () => share(t)],
  })));
  if (!tracks.length) toast("Здесь нет треков");
}

const guard = (work) => work().catch((e) => toast(e.message));

async function showLists() {
  const { items } = await call("/me/playlists?limit=50");
  const chip = (name, load) => {
    const b = Object.assign(document.createElement("button"), { textContent: name });
    b.onclick = () => guard(async () => showTracks(await load()));
    return b;
  };
  $("#spLists").replaceChildren(
    chip("♥ Любимые", async () => (await call("/me/tracks?limit=50")).items.map((i) => i.track)),
    ...items.filter(Boolean).map((p) => chip(p.name, async () =>
      (await call(`/playlists/${p.id}/items?limit=50`)).items.map((i) => i.item || i.track))),
  );
}

function startPlayer() {
  window.onSpotifyWebPlaybackSDKReady = () => {
    player = new Spotify.Player({ name: "Tunebox", volume: level, getOAuthToken: (cb) => guard(async () => cb(await accessToken())) });
    player.addListener("ready", (e) => (deviceId = e.device_id));
    player.addListener("account_error", () => toast("Для воспроизведения нужен Spotify Premium", 8000));
    player.addListener("initialization_error", () => toast("Этот браузер не умеет играть Spotify (нужен DRM/Widevine)", 8000));
    player.addListener("authentication_error", () => toast("Spotify просит войти заново", 8000));
    player.addListener("player_state_changed", (s) => {
      if (!s || !active) return;
      // SDK не сообщает о конце трека: пауза в нуле после проигрывания означает конец
      const ended = s.paused && s.position === 0 && !last.paused && s.track_window.previous_tracks.length > 0;
      last = { position: s.position / 1000, duration: s.duration / 1000, paused: s.paused, at: Date.now() };
      report(last.position, last.duration, last.paused);
      if (ended) { active = false; finished(); }
    });
    player.connect();
  };
  document.head.append(Object.assign(document.createElement("script"), { src: "https://sdk.scdn.co/spotify-player.js" }));
  setInterval(() => {
    if (active && !last.paused) report(Math.min(last.position + (Date.now() - last.at) / 1000, last.duration), last.duration, false);
  }, 500);
}

export function onState(onProgress, onEnd) { report = onProgress; finished = onEnd; }

export async function play(uri) {
  if (!deviceId) throw new Error("Плеер Spotify ещё подключается, нажмите ещё раз");
  await player.activateElement();
  last.paused = true;
  active = true;
  await call(`/me/player/play?device_id=${deviceId}`, { method: "PUT", body: JSON.stringify({ uris: [uri] }) });
}
export async function pause() { if (active) { active = false; await player?.pause(); } }
export const toggle = () => player?.togglePlay();
export const seek = (part) => player?.seek(Math.round(part * last.duration * 1000));
export function volume(value) { level = value; player?.setVolume(value); }

export async function init(onPlayList, onShare) {
  playList = onPlayList;
  share = onShare;
  $("#redirect").textContent = redirectUri;
  $("#clientId").value = localStorage.clientId || "";
  $("#spLogin").onsubmit = (e) => {
    e.preventDefault();
    const id = $("#clientId").value.trim();
    if (!/^[0-9a-f]{32}$/i.test(id)) return toast("Client ID состоит из 32 символов (цифры и a–f)");
    guard(() => login(id));
  };
  $("#spLogout").onclick = () => { localStorage.removeItem("spotify"); location.reload(); };
  $("#spSearch").onsubmit = (e) => {
    e.preventDefault();
    guard(async () => showTracks((await call(`/search?type=track&limit=10&q=${encodeURIComponent($("#spQuery").value)}`)).tracks.items));
  };

  let returned = false;
  if (location.pathname === "/callback") {
    returned = true;
    const params = new URLSearchParams(location.search);
    history.replaceState(null, "", "/");
    if (params.get("code") && params.get("state") === sessionStorage.state) {
      await guard(() => requestToken({ grant_type: "authorization_code", code: params.get("code"), redirect_uri: redirectUri, code_verifier: sessionStorage.verifier }));
    } else toast("Вход в Spotify отменён");
  }
  if (tokens()) {
    $("#spSetup").hidden = true;
    $("#spBrowse").hidden = false;
    $("#spLogout").hidden = false;
    startPlayer();
    guard(showLists);
  }
  return returned;
}
