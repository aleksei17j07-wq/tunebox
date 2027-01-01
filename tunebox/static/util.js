export const $ = (selector) => document.querySelector(selector);

export async function api(url, { json, ...options } = {}) {
  if (json) Object.assign(options, { method: "POST", body: JSON.stringify(json), headers: { ...options.headers, "Content-Type": "application/json" } });
  const response = await fetch(url, options);
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new Error(data?.error || `Ошибка ${response.status}`);
  return data;
}

export const clock = (s) => `${Math.floor((s || 0) / 60)}:${String(Math.floor((s || 0) % 60)).padStart(2, "0")}`;

let timer;
export function toast(message, ms = 4000) {
  const box = $("#toast");
  box.textContent = message;
  box.hidden = false;
  clearTimeout(timer);
  if (ms) timer = setTimeout(() => (box.hidden = true), ms);
}

// Только textContent: названия треков приходят из чужих файлов и сервисов.
export function row(track, { tag = "", current = false, onPlay, button, buttons = button ? [button] : [] }) {
  const el = (name, text = "", cls = "") => Object.assign(document.createElement(name), { textContent: text, className: cls });
  const li = el("li", "", current ? "current" : "");
  li.dataset.id = track.id ?? "";
  li.onclick = onPlay;
  const cover = el("div", "", track.art ? "cover has" : "cover");
  if (track.art) cover.style.backgroundImage = `url("${track.art}")`;
  const text = el("div");
  text.append(el("b", track.title), el("span", track.artist));
  li.append(cover, text, el("div", tag, "tag"));
  for (const [label, title, action] of buttons) {
    const b = Object.assign(el("button", label), { title });
    b.onclick = (e) => { e.stopPropagation(); action(); };
    li.append(b);
  }
  return li;
}
