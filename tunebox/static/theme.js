// Темы оформления, свой фон и снег. Настройки хранятся только на этом компьютере.
const THEMES = { default: "Обычная", sky: "Небо", sakura: "Сакура", winter: "Новый год", custom: "Своя картинка" };
const el = (tag, props = {}, ...children) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
};

function apply(name) {
  if (!THEMES[name] || (name === "custom" && !localStorage.wallpaper)) name = "default";
  localStorage.theme = name;
  document.documentElement.dataset.theme = name;
  document.documentElement.style.setProperty("--wallpaper",
    name === "custom" ? `url("${localStorage.wallpaper}")` : name === "default" ? "none" : `url("/static/theme-${name}.svg")`);
  buttons.forEach((b) => b.classList.toggle("primary", b.value === name));
}

// Уменьшаем картинку, чтобы она поместилась в память браузера
async function saveWallpaper(file) {
  const image = await createImageBitmap(file);
  const scale = Math.min(1, 1920 / Math.max(image.width, image.height));
  const canvas = el("canvas", { width: image.width * scale, height: image.height * scale });
  canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
  localStorage.wallpaper = canvas.toDataURL("image/jpeg", 0.85);
}

// ---------- снег ----------
const snow = el("canvas", { id: "snow" });
const pen = snow.getContext("2d");
let flakes = [];
let frame = 0;
let before = 0;

function resize() {
  snow.width = innerWidth;
  snow.height = innerHeight;
  flakes = Array.from({ length: Math.round(innerWidth / 14) }, () => ({
    x: Math.random() * innerWidth, y: Math.random() * innerHeight,
    size: 1.5 + Math.random() * 3, phase: Math.random() * 6,
  }));
}

function fall(now) {
  const seconds = Math.min((now - before) / 1000, 0.05);
  before = now;
  pen.clearRect(0, 0, snow.width, snow.height);
  pen.strokeStyle = pen.fillStyle = "#fff";
  for (const f of flakes) {
    f.y += (14 + f.size * 12) * seconds;
    f.x += Math.sin(now / 1000 + f.phase) * 12 * seconds;
    if (f.y > snow.height + 6) { f.y = -6; f.x = Math.random() * snow.width; }
    pen.globalAlpha = 0.35 + f.size / 8;
    pen.beginPath();
    if (f.size < 3.2) {
      pen.arc(f.x, f.y, f.size / 1.6, 0, Math.PI * 2);
      pen.fill();
    } else { // крупные рисуем шестиконечными снежинками
      for (let i = 0; i < 3; i++) {
        const dx = Math.cos((i * Math.PI) / 3) * f.size * 1.7;
        const dy = Math.sin((i * Math.PI) / 3) * f.size * 1.7;
        pen.moveTo(f.x - dx, f.y - dy);
        pen.lineTo(f.x + dx, f.y + dy);
      }
      pen.stroke();
    }
  }
  frame = requestAnimationFrame(fall);
}

function setSnow(on) {
  localStorage.snow = on ? "on" : "off";
  snow.hidden = !on;
  cancelAnimationFrame(frame);
  if (on) { before = performance.now(); frame = requestAnimationFrame(fall); }
}

// ---------- меню ----------
const file = el("input", { type: "file", accept: "image/*", hidden: true });
const buttons = Object.entries(THEMES).map(([value, label]) => el("button", {
  type: "button", value, textContent: label,
  onclick: () => (value === "custom" ? file.click() : apply(value)),
}));
file.onchange = async () => {
  try {
    await saveWallpaper(file.files[0]);
    apply("custom");
  } catch {
    alert("Не получилось открыть эту картинку, попробуйте JPG или PNG поменьше");
  }
  file.value = "";
};
const snowBox = el("input", { type: "checkbox", onchange: () => setSnow(snowBox.checked) });
const dialog = el("dialog", { id: "themes" },
  el("p", { textContent: "Оформление" }),
  el("div", { className: "chips" }, ...buttons),
  el("label", {}, snowBox, " Снежинки"),
  file,
  el("form", { method: "dialog" }, el("button", { textContent: "Готово" })));

document.body.append(snow, dialog);
(document.querySelector("nav") || document.querySelector(".wrap")).append(
  el("button", { id: "themeButton", type: "button", textContent: "🎨 Темы", onclick: () => dialog.showModal() }));

window.addEventListener("resize", resize);
resize();
apply(localStorage.theme || "winter");
// снег включён сам, если в системе не просили убрать анимацию
snowBox.checked = localStorage.snow ? localStorage.snow === "on" : !matchMedia("(prefers-reduced-motion: reduce)").matches;
setSnow(snowBox.checked);
