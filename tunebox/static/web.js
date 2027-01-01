import * as spotify from "./spotify.js";
import { $, api, row, toast } from "./util.js";

let spotifyQueue = [];
let spotifyIndex = -1;
let scWidget = null;
let currentScUrl = "";
let lists = [];
let selectedList = null;
let account = null;
const apiCall = (url, options = {}) => api(url, {
  ...options,
  headers: { ...options.headers, ...(localStorage.token ? { Authorization: `Bearer ${localStorage.token}` } : {}) },
});
const showNow = (title, artist = "") => {
  $("#webNowTitle").textContent = title;
  $("#webNowArtist").textContent = artist;
};
const setTab = (name) => {
  document.querySelectorAll("[data-tab]").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  document.querySelectorAll(".web-section").forEach((s) => (s.hidden = s.id !== name));
  if (name === "shared") loadPlaylists();
};
document.querySelectorAll("[data-tab]").forEach((b) => (b.onclick = () => setTab(b.dataset.tab)));

function playSpotifyList(items, index) {
  spotifyQueue = items;
  spotifyIndex = index;
  const track = items[index];
  if (!track) return;
  showNow(track.title, track.artist);
  spotify.play(track.uri).catch((e) => toast(e.message));
}

async function addToShared(track) {
  if (!account) return toast("Сначала войди в аккаунт Tunebox на вкладке «Общие плейлисты»");
  if (!lists.length) return toast("Сначала создай общий плейлист");
  const choice = prompt(`В какой плейлист добавить?\n${lists.map((p, i) => `${i + 1}. ${p.name}`).join("\n")}\n\nВведи номер:`);
  const p = lists[Number(choice) - 1];
  if (!p) return;
  try {
    await apiCall(`/api/playlists/${p.id}/items`, { json: {
      source: track.source, ref: track.ref, title: track.title, artist: track.artist,
    }});
    toast(`Добавлено в «${p.name}»`);
  } catch (e) { toast(e.message); }
}

// Spotify — официальный SDK и OAuth PKCE из существующего модуля проекта.
await spotify.init(playSpotifyList, async (track) => addToShared({
  source: "spotify", ref: track.uri, title: track.title, artist: track.artist,
}));

// SoundCloud — официальный embed widget, без скачивания треков.
function openSoundCloud(url, title = "SoundCloud", artist = "") {
  if (!/^https:\/\/(www\.|m\.)?soundcloud\.com\/[\w-]+\/[\w-]+/.test(url)) {
    toast("Вставь публичную ссылку на трек SoundCloud"); return;
  }
  currentScUrl = url;
  const src = "https://w.soundcloud.com/player/?" + new URLSearchParams({
    url, auto_play: "true", hide_related: "false", show_comments: "true",
    show_user: "true", show_reposts: "false", visual: "true",
  });
  $("#scPlayer").replaceChildren(Object.assign(document.createElement("iframe"), {
    src, allow: "autoplay", title: "SoundCloud player",
  }));
  const iframe = $("#scPlayer iframe");
  const script = document.createElement("script");
  script.src = "https://w.soundcloud.com/player/api.js";
  script.onload = () => {
    if (window.SC?.Widget) {
      scWidget = window.SC.Widget(iframe);
      scWidget.bind(window.SC.Widget.Events.PLAY, () => showNow(title, artist || "SoundCloud"));
    }
  };
  document.head.append(script);
  $("#scShareForm").hidden = false;
  $("#scTitle").value = title;
  $("#scArtist").value = artist;
  showNow(title, artist || "SoundCloud");
}
$("#scForm").onsubmit = (e) => {
  e.preventDefault();
  openSoundCloud($("#scUrl").value.trim());
};
$("#scShareForm").onsubmit = async (e) => {
  e.preventDefault();
  await addToShared({ source: "soundcloud", ref: currentScUrl,
    title: $("#scTitle").value.trim() || "SoundCloud", artist: $("#scArtist").value.trim() });
};

// Общие плейлисты: те же API и таблицы, что использует сайт Tunebox.
async function refreshAccount() {
  if (!localStorage.token) account = null;
  else {
    try {
      lists = await apiCall("/api/playlists");
      account = { username: localStorage.username || "Аккаунт" };
    } catch { account = null; localStorage.removeItem("token"); localStorage.removeItem("username"); }
  }
  $("#authForm").hidden = !!account;
  $("#sharedBox").hidden = !account;
  $("#accountName").textContent = account?.username || "";
  if (account) renderPlaylistButtons();
}
async function loadPlaylists() {
  if (!account) return;
  try {
    lists = await apiCall("/api/playlists");
    const active = lists.find((p) => p.id === selectedList) || lists[0];
    selectedList = active?.id ?? null;
    renderPlaylistButtons();
    renderPlaylist();
  } catch (e) { toast(e.message); }
}
function renderPlaylistButtons() {
  $("#playlistButtons").replaceChildren(...lists.map((p) => {
      const b = document.createElement("button");
      b.textContent = p.name;
      b.classList.toggle("primary", p.id === selectedList);
      b.onclick = () => { selectedList = p.id; renderPlaylist(); };
      return b;
    }));
}
function renderPlaylist() {
  const p = lists.find((x) => x.id === selectedList);
  $("#playlistInfo").textContent = p ? `Участники: ${p.members.join(", ")}` : "Создай плейлист или присоединись по ссылке-приглашению.";
  if (!p) { $("#playlistTracks").replaceChildren(); return; }
  $("#playlistTracks").replaceChildren(...p.items.map((t) => {
    const item = row({ title: t.title, artist: t.artist || t.source }, {
      tag: t.source,
      onPlay: () => {
        if (t.source === "spotify") playSpotifyList([{ uri: t.ref, title: t.title, artist: t.artist }], 0);
        else if (t.source === "soundcloud") { setTab("soundcloud"); $("#scUrl").value = t.ref; openSoundCloud(t.ref, t.title, t.artist); }
      },
      button: ["✕", "Убрать из плейлиста", async () => {
        try { await apiCall(`/api/playlists/${p.id}/items/${t.id}`, { method: "DELETE" }); await loadPlaylists(); }
        catch (e) { toast(e.message); }
      }],
    });
    return item;
  }));
}
$("#authForm").onsubmit = async (e) => {
  e.preventDefault();
  try {
    const action = e.submitter?.value || "login";
    const result = await api(`/api/${action}`, { json: { username: $("#username").value, password: $("#password").value } });
    localStorage.token = result.token;
    localStorage.username = result.username;
    $("#password").value = "";
    await refreshAccount();
  } catch (err) { toast(err.message); }
};
$("#logout").onclick = async () => {
  await apiCall("/api/logout", { method: "POST" }).catch(() => {});
  localStorage.removeItem("token"); localStorage.removeItem("username");
  account = null; lists = []; refreshAccount();
};
$("#newPlaylist").onsubmit = async (e) => {
  e.preventDefault();
  try { selectedList = (await apiCall("/api/playlists", { json: { name: $("#playlistName").value } })).id; $("#playlistName").value = ""; await loadPlaylists(); }
  catch (err) { toast(err.message); }
};
$("#joinPlaylist").onsubmit = async (e) => {
  e.preventDefault();
  const match = $("#inviteLink").value.match(/\/join\/([\w-]+)/);
  if (!match) return toast("Вставь полную ссылку-приглашение Tunebox");
  try { selectedList = (await apiCall(`/api/invites/${match[1]}/join`, { method: "POST" })).id; $("#inviteLink").value = ""; await loadPlaylists(); }
  catch (err) { toast(err.message); }
};

$("#webPlay").onclick = async () => {
  if (scWidget) { scWidget.toggle(); return; }
  if (spotifyQueue[spotifyIndex]) await spotify.toggle();
  else toast("Сначала выбери трек в Spotify или SoundCloud");
};
await refreshAccount();
setInterval(() => {
  if (!$("#shared").hidden && account) loadPlaylists();
}, 12000);

if ("serviceWorker" in navigator) window.addEventListener("load",()=>navigator.serviceWorker.register("/sw.js").catch(()=>{}));
let installPrompt=null; const installButton=document.querySelector("#installApp");
window.addEventListener("beforeinstallprompt",event=>{event.preventDefault();installPrompt=event;if(installButton)installButton.hidden=false;});
if(installButton)installButton.addEventListener("click",async()=>{if(!installPrompt)return;installPrompt.prompt();await installPrompt.userChoice;installPrompt=null;installButton.hidden=true;});
window.addEventListener("appinstalled",()=>{if(installButton)installButton.hidden=true;});
