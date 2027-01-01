import * as shared from "./shared.js";
import * as spotify from "./spotify.js";
import { $, api, row, toast, clock } from "./util.js";

const audio = $("#audio");
let library = [];
let playlists = [];
let selected = null;
let queue = [];
let index = -1;
let shuffle = false;
let repeat = false;
const current = () => queue[index];

// ---------- воспроизведение ----------
const fromLibrary = (t) => ({
  ...t, src: `/audio/${t.file}`, art: t.cover && `/covers/${t.cover}`,
});

async function playAt(i) {
  index = i;
  const track = current();
  if (!track) return;
  showNow(track);
  try {
    if (track.source === "spotify") {
      audio.pause();
      await spotify.play(track.uri);
    } else {
      await spotify.pause();
      audio.src = track.src;
      await audio.play();
    }
  } catch (error) {
    toast(error.message);
  }
}

function playList(list, i) {
  queue = list.slice();
  playAt(i);
}

function step(direction) {
  if (!queue.length) return;
  let i = index + direction;
  if (shuffle && direction > 0 && queue.length > 1) {
    do i = Math.floor(Math.random() * queue.length); while (i === index);
  }
  playAt((i + queue.length) % queue.length);
}

const ended = () => (repeat ? playAt(index) : step(1));

function toggle() {
  if (!current()) return library.length && playList(library.map(fromLibrary), 0);
  if (current().source === "spotify") return spotify.toggle();
  audio.paused ? audio.play() : audio.pause();
}

function showNow(track) {
  $("#nowTitle").textContent = track.title;
  $("#nowArtist").textContent = track.artist;
  const cover = $("#nowCover");
  cover.classList.toggle("has", !!track.art);
  cover.style.backgroundImage = track.art ? `url("${track.art}")` : "";
  document.title = `${track.title} — Tunebox`;
  document.querySelectorAll(".list li").forEach((li) => li.classList.toggle("current", li.dataset.id === track.id));
  // медиа-клавиши и плеер в панели рабочего стола (MPRIS через браузер)
  if ("mediaSession" in navigator) {
    navigator.mediaSession.metadata = new MediaMetadata({
      title: track.title, artist: track.artist,
      artwork: track.art ? [{ src: track.art }] : [],
    });
  }
}

function showProgress(position, duration, paused) {
  $("#play").textContent = paused ? "▶︎" : "⏸︎";
  $("#pos").textContent = clock(position);
  $("#dur").textContent = clock(duration);
  if (!seeking) $("#seek").value = duration ? (position / duration) * 1000 : 0;
}

let seeking = false;
const local = () => current() && current().source !== "spotify";
for (const event of ["timeupdate", "play", "pause", "loadedmetadata"]) {
  audio.addEventListener(event, () => local() && showProgress(audio.currentTime, audio.duration || 0, audio.paused));
}
audio.addEventListener("ended", ended);
spotify.onState((position, duration, paused) => !local() && showProgress(position, duration, paused), ended);

$("#play").onclick = toggle;
$("#next").onclick = () => step(1);
$("#prev").onclick = () => step(-1);
$("#shuffle").onclick = (e) => e.target.classList.toggle("on", (shuffle = !shuffle));
$("#repeat").onclick = (e) => e.target.classList.toggle("on", (repeat = !repeat));
$("#seek").oninput = () => (seeking = true);
$("#seek").onchange = (e) => {
  seeking = false;
  const part = e.target.value / 1000;
  if (local()) audio.currentTime = part * audio.duration;
  else spotify.seek(part);
};
const setVolume = () => {
  audio.volume = +$("#volume").value;
  spotify.volume(audio.volume);
  localStorage.volume = audio.volume;
};
$("#volume").value = localStorage.volume ?? 0.8;
$("#volume").oninput = setVolume;
setVolume();
document.addEventListener("keydown", (e) => {
  if (e.code === "Space" && !e.target.closest("input, button")) { e.preventDefault(); toggle(); }
});
if ("mediaSession" in navigator) {
  const actions = { play: toggle, pause: toggle, nexttrack: () => step(1), previoustrack: () => step(-1) };
  for (const [name, handler] of Object.entries(actions)) navigator.mediaSession.setActionHandler(name, handler);
}

// ---------- библиотека ----------
const SOURCES = { osu: "osu!", soundcloud: "SoundCloud" };

function renderLibrary() {
  const text = $("#filter").value.toLowerCase();
  const playlist = playlists.find((p) => p.id === selected);
  const tracks = playlist
    ? playlist.tracks.map((id) => library.find((t) => t.id === id)).filter(Boolean)
    : library;
  renderChips(playlist);
  const shown = tracks.map(fromLibrary).filter((t) => `${t.artist} ${t.title}`.toLowerCase().includes(text));
  const list = $("#tracks");
  list.replaceChildren(...shown.map((t, i) => row(t, {
    tag: SOURCES[t.source],
    current: current()?.id === t.id,
    onPlay: () => playList(shown, i),
    buttons: [["＋", "В общий плейлист", () => shared.share(t)], ["✕", "Удалить", async () => {
      if (!confirm(`Удалить «${t.title}» из библиотеки?`)) return;
      await api(`/api/tracks/${t.id}`, { method: "DELETE" }).catch((e) => toast(e.message));
      refresh();
    }]],
  })));
  if (!shown.length) {
    const empty = document.createElement("div");
    empty.className = "empty";
    empty.textContent = library.length ? "Ничего не найдено" : "Пока пусто. Добавьте osu! карту или трек из SoundCloud.";
    list.append(empty);
  }
}
$("#filter").oninput = renderLibrary;

function renderChips(playlist) {
  const chip = (label, onclick, cls = "") =>
    Object.assign(document.createElement("button"), { textContent: label, onclick, className: cls });
  const choose = (id) => () => { selected = id; renderLibrary(); };
  const chips = playlists.length ? [
    chip("Все треки", choose(null), playlist ? "" : "primary"),
    ...playlists.map((p) => chip(p.name, choose(p.id), p === playlist ? "primary" : "")),
  ] : [];
  if (playlist) chips.push(chip("✕ Убрать плейлист", async () => {
    if (!confirm(`Убрать плейлист «${playlist.name}»? Треки останутся в библиотеке.`)) return;
    await api(`/api/playlists/${playlist.id}`, { method: "DELETE" }).catch((e) => toast(e.message));
    refresh();
  }));
  $("#playlists").replaceChildren(...chips);
}

async function refresh() {
  [library, playlists] = await Promise.all([api("/api/tracks"), api("/api/playlists")]);
  renderLibrary();
  shared.render();
}

async function follow(job) {
  for (;;) {
    const { state, message } = await api(`/api/jobs/${job}`);
    toast(message, state === "running" ? 0 : 5000);
    if (state !== "running") return refresh();
    await new Promise((r) => setTimeout(r, 800));
  }
}

// ---------- osu! ----------
async function upload(files) {
  let added = 0;
  const errors = [];
  for (const [i, file] of [...files].entries()) {
    toast(`Конвертирую ${i + 1} из ${files.length}: ${file.name}`, 0);
    const body = new FormData();
    body.append("file", file);
    try { added += (await api("/api/osu/upload", { method: "POST", body })).added; }
    catch (e) { errors.push(`${file.name}: ${e.message}`); }
  }
  toast([`Добавлено треков: ${added}`, ...errors].join(". "), 6000);
  refresh();
}
$("#osz").onchange = (e) => { upload(e.target.files).then(() => (e.target.value = "")); };
const drop = $("#drop");
window.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
window.addEventListener("dragleave", () => drop.classList.remove("over"));
window.addEventListener("drop", (e) => {
  e.preventDefault();
  drop.classList.remove("over");
  if (e.dataTransfer.files.length) upload(e.dataTransfer.files);
});
$("#scan").onsubmit = (e) => {
  e.preventDefault();
  api("/api/osu/scan", { json: { path: $("#songs").value } }).then((r) => follow(r.job)).catch((err) => toast(err.message));
};

// ---------- SoundCloud ----------
const scAdd = (url) => api("/api/soundcloud/add", { json: { url } }).then((r) => follow(r.job)).catch((e) => toast(e.message));
$("#scLink").onsubmit = (e) => { e.preventDefault(); scAdd($("#scUrl").value); };
async function showProfile(name) {
  toast("Открываю профиль", 0);
  try {
    const found = await api(`/api/soundcloud/profile?name=${encodeURIComponent(name)}`);
    localStorage.scName = name;
    $("#scLists").replaceChildren(...found.map((p) => row({ title: p.title, artist: "Плейлист SoundCloud" }, {
      onPlay: () => scAdd(p.url),
      button: ["⤓", "Скачать", () => scAdd(p.url)],
    })));
    toast(`Найдено: ${found.length}`);
  } catch (err) { toast(err.message); }
}
$("#scProfile").onsubmit = (e) => { e.preventDefault(); showProfile($("#scName").value); };
$("#scName").value = localStorage.scName || "";
$("#scSearch").onsubmit = async (e) => {
  e.preventDefault();
  toast("Ищу в SoundCloud", 0);
  try {
    const found = await api(`/api/soundcloud/search?q=${encodeURIComponent($("#scQuery").value)}`);
    $("#scResults").replaceChildren(...found.map((t) => row(t, {
      tag: t.duration ? clock(t.duration) : "",
      onPlay: () => scAdd(t.url),
      button: ["⤓", "Скачать", () => scAdd(t.url)],
    })));
    toast(found.length ? `Найдено: ${found.length}` : "Ничего не найдено");
  } catch (err) { toast(err.message); }
};

// ---------- навигация ----------
function show(view) {
  document.querySelectorAll("nav button").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  document.querySelectorAll("main section").forEach((s) => (s.hidden = s.id !== view));
}
document.querySelectorAll("nav button").forEach((b) => (b.onclick = () => show(b.dataset.view)));

const info = await api("/api/info");
$("#songs").value = info.songs_dirs[0] ?? "";
await shared.init({
  playList,
  local: () => library.map(fromLibrary),
  download: scAdd,
});
await refresh();
if (await spotify.init(playList, shared.share)) show("spotify");
