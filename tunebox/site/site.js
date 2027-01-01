import { $, api, row, toast } from "./util.js";

const code = location.pathname.match(/^\/join\/([\w-]+)$/)?.[1];
const call = (url, options = {}) =>
  api(url, { ...options, headers: { ...options.headers, Authorization: `Bearer ${localStorage.token}` } });

async function render() {
  let playlists = null;
  if (localStorage.token) {
    try { playlists = await call("/api/playlists"); }
    catch { localStorage.removeItem("token"); }
  }
  $("#auth").hidden = !!playlists;
  $("#account").hidden = !playlists;
  $("#joinButton").hidden = !playlists;
  if (!playlists) return;
  $("#who").textContent = localStorage.username;
  $("#mine").replaceChildren(...playlists.map((p) => row(
    { title: p.name, artist: `Участники: ${p.members.join(", ")}` },
    {
      tag: `треков: ${p.items.length}`,
      onPlay: () => copy(p.invite_url),
      button: ["🔗", "Скопировать ссылку-приглашение", () => copy(p.invite_url)],
    },
  )));
}

async function copy(link) {
  try {
    await navigator.clipboard.writeText(link);
    toast("Ссылка скопирована");
  } catch { prompt("Ссылка-приглашение", link); }
}

$("#authForm").onsubmit = async (e) => {
  e.preventDefault();
  try {
    const result = await api(`/api/${e.submitter?.value || "login"}`, {
      json: { username: $("#username").value, password: $("#password").value },
    });
    localStorage.token = result.token;
    localStorage.username = result.username;
    $("#password").value = "";
    await render();
  } catch (error) { toast(error.message); }
};

$("#logout").onclick = async () => {
  await call("/api/logout", { method: "POST" }).catch(() => {});
  localStorage.removeItem("token");
  render();
};

$("#joinButton").onclick = async () => {
  try {
    const { name } = await call(`/api/invites/${code}/join`, { method: "POST" });
    toast(`Плейлист «${name}» теперь общий. Он уже в вашем плеере, на вкладке «Общие».`, 8000);
    $("#joinButton").textContent = "Вы участник";
    $("#joinButton").disabled = true;
    await render();
    $("#joinButton").hidden = false;
  } catch (error) { toast(error.message); }
};

if (code) {
  $("#invite").hidden = false;
  try {
    const invite = await api(`/api/invites/${code}`);
    $("#inviteName").textContent = invite.name;
    $("#inviteInfo").textContent = `${invite.owner} приглашает вас в общий плейлист. Треков: ${invite.count}. Войдите или зарегистрируйтесь, чтобы присоединиться.`;
  } catch (error) {
    $("#inviteName").textContent = error.message;
    $("#joinButton").remove();
  }
}
render();
