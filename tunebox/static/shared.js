// Аккаунт и общие плейлисты. Сами файлы не передаются: у каждого играет своя копия.
import { $, api, row, toast } from "./util.js";

let app;
let username = null;
let lists = [];
let selected = null;

const fail = (error) => toast(error.message, 6000);
const button = (textContent, onclick, className = "") =>
  Object.assign(document.createElement("button"), { textContent, onclick, className, type: "button" });

// Чем трек опознаётся у другого человека
const refOf = (t) => ({ spotify: t.uri, soundcloud: t.url, osu: t.key })[t.source];

async function load() {
  lists = username ? await api("/api/shared") : [];
}

// Находит у себя трек из общего плейлиста
function resolve(item, library) {
  if (item.source === "spotify") {
    return { id: `sp-${item.ref.split(":").at(-1)}`, uri: item.ref, source: "spotify", title: item.title, artist: item.artist };
  }
  return library.find((t) => refOf(t) === item.ref);
}

export function render() {
  $("#authForm").hidden = !!username;
  $("#sharedBox").hidden = !username;
  $("#signOut").hidden = !username;
  $("#me").textContent = username || "";
  if (!username) return;

  const playlist = lists.find((p) => p.id === selected) || lists[0];
  selected = playlist?.id ?? null;
  $("#sharedChips").replaceChildren(...lists.map((p) =>
    button(p.name, () => { selected = p.id; reload(); }, p === playlist ? "primary" : "")));
  if (!playlist) {
    $("#sharedActions").replaceChildren();
    $("#sharedTracks").replaceChildren();
    return;
  }

  const library = app.local();
  const entries = playlist.items.map((item) => ({ item, track: resolve(item, library) }));
  const playable = entries.filter((e) => e.track).map((e) => e.track);
  const missing = entries.filter((e) => !e.track && e.item.source === "soundcloud");

  const actions = [
    button("🔗 Скопировать ссылку", async () => {
      try { await navigator.clipboard.writeText(playlist.invite_url); toast("Ссылка скопирована. Отправьте её другу."); }
      catch { prompt("Ссылка-приглашение", playlist.invite_url); }
    }),
    button(playlist.owner ? "Удалить у всех" : "Выйти из плейлиста", async () => {
      const question = playlist.owner ? `Удалить «${playlist.name}» у всех участников?` : `Выйти из «${playlist.name}»?`;
      if (!confirm(question)) return;
      await api(`/api/shared/${playlist.id}`, { method: "DELETE" }).catch(fail);
      reload();
    }),
    Object.assign(document.createElement("span"), { className: "tag", textContent: `Участники: ${playlist.members.join(", ")}` }),
  ];
  $("#sharedActions").replaceChildren(...actions);

  $("#sharedTracks").replaceChildren(...entries.map(({ item, track }) => {
    const play = () => {
      if (track) return app.playList(playable, playable.indexOf(track));
      if (item.source === "soundcloud") return app.download(item.ref);
      window.open(`https://osu.ppy.sh/beatmapsets?q=${encodeURIComponent(`${item.artist} ${item.title}`)}`, "_blank", "noopener");
    };
    const status = track ? "" : item.source === "osu" ? "нет у вас: найти карту" : "нажмите, чтобы скачать";
    return row({ ...item, id: track?.id, art: track?.art }, {
      tag: status || `добавил ${item.added_by}`,
      onPlay: play,
      button: ["✕", "Убрать из плейлиста", async () => {
        await api(`/api/shared/${playlist.id}/items/${item.id}`, { method: "DELETE" }).catch(fail);
        reload();
      }],
    });
  }));
  if (missing.length) $("#sharedActions").append(button(`⤓ Скачать недостающие (${missing.length})`, async () => {
    for (const { item } of missing) await app.download(item.ref);
    render();
  }));
}

async function reload() {
  try { await load(); } catch (error) { fail(error); }
  render();
}

export async function share(track) {
  if (!username) return toast("Сначала войдите на вкладке «Общие»");
  const ref = refOf(track);
  if (!ref) return toast("Этот трек скачан старой версией: удалите его и скачайте заново");
  await reload();
  if (!lists.length) return toast("Сначала создайте плейлист на вкладке «Общие»");
  $("#pickerList").replaceChildren(...lists.map((p) => button(p.name, async () => {
    $("#picker").close();
    try {
      await api(`/api/shared/${p.id}/items`, { json: { source: track.source, ref, title: track.title, artist: track.artist } });
      toast(`Добавлено в «${p.name}»`);
      reload();
    } catch (error) { fail(error); }
  })));
  $("#picker").showModal();
}

export async function init(options) {
  app = options;
  $("#pickerClose").onclick = () => $("#picker").close();
  $("#authForm").onsubmit = async (e) => {
    e.preventDefault();
    try {
      ({ username } = await api(`/api/account/${e.submitter?.value || "login"}`, {
        json: { username: $("#username").value, password: $("#password").value },
      }));
      $("#password").value = "";
      reload();
    } catch (error) { fail(error); }
  };
  $("#signOut").onclick = async () => {
    await api("/api/account/logout", { method: "POST" }).catch(fail);
    username = null;
    render();
  };
  $("#newShared").onsubmit = async (e) => {
    e.preventDefault();
    try {
      selected = (await api("/api/shared", { json: { name: $("#sharedName").value } })).id;
      $("#sharedName").value = "";
      reload();
    } catch (error) { fail(error); }
  };
  $("#joinShared").onsubmit = async (e) => {
    e.preventDefault();
    try {
      selected = (await api("/api/shared/join", { json: { link: $("#joinLink").value } })).id;
      $("#joinLink").value = "";
      reload();
    } catch (error) { fail(error); }
  };
  // изменения друга подтягиваются, пока открыта вкладка
  document.querySelector('[data-view="shared"]').addEventListener("click", reload);
  setInterval(() => { if (!$("#shared").hidden && username) reload(); }, 15000);

  username = (await api("/api/account")).username;
  // сайт может быть недоступен, плеер всё равно должен запуститься
  load().then(render, () => {});
}
