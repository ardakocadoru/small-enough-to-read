import { SESSION } from "./session.js";

const $ = (selector) => document.querySelector(selector);
const items = [...document.querySelectorAll("[data-step]")];
const lines = [...document.querySelectorAll(".line")];
const wide = matchMedia("(min-width: 821px)");
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const SVG = "http://www.w3.org/2000/svg";
let current = 0;

function make(tag, text = "", className = "") {
  const element = document.createElement(tag);
  element.textContent = text;
  if (className) element.className = className;
  return element;
}

function goToLine(number, focus) {
  const line = lines[number - 1];
  line.scrollIntoView({ block: "center", behavior: calm.matches ? "auto" : "smooth" });
  if (focus) {
    line.tabIndex = -1;
    line.focus({ preventScroll: true });
  }
}

function markLines({ lines: ran }) {
  const set = new Set(ran);
  lines.forEach((line, index) => line.classList.toggle("ran", set.has(index + 1)));
  $("#count").textContent = ran.length
    ? `${ran.length} of ${lines.length} lines ran`
    : "Git did this step, so no lines ran";

  // The strip beside the paper shows the whole program at once.
  const picture = document.createElementNS(SVG, "svg");
  picture.setAttribute("viewBox", `0 0 1 ${lines.length}`);
  picture.setAttribute("preserveAspectRatio", "none");
  for (const number of ran) {
    const bar = document.createElementNS(SVG, "rect");
    bar.setAttribute("y", number - 1);
    bar.setAttribute("width", 1);
    bar.setAttribute("height", 1);
    picture.append(bar);
  }
  $("#map").replaceChildren(picture);
}

function listCalls({ calls }) {
  const box = $("#calls");
  box.replaceChildren();
  for (const name of calls.filter((name) => SESSION.names[name])) {
    const link = make("a", name);
    link.href = `#L${SESSION.names[name]}`;
    link.addEventListener("click", (event) => {
      event.preventDefault();
      goToLine(SESSION.names[name], true);
    });
    box.append(link, " ");
  }
  $("#ran").hidden = !calls.length;
}

function shorten(path) {
  const found = path.match(/^\.git\/objects\/(..)\/(.{5})/);
  return found ? `.git/objects/${found[1]}/${found[2]}…` : path;
}

function openObject(name) {
  const file = document.getElementById(`o${name}`);
  file.open = true;
  file.scrollIntoView({ block: "nearest", behavior: calm.matches ? "auto" : "smooth" });
  file.querySelector("summary").focus({ preventScroll: true });
}

function showContent(text) {
  const box = make("pre", "", "content");
  if (!text) box.append(make("em", "Empty"));
  // Names of other objects become buttons that open them.
  for (const part of text.trimEnd().split(/([0-9a-f]{40})/)) {
    if (!/^[0-9a-f]{40}$/.test(part)) {
      box.append(part);
      continue;
    }
    const button = make("button", part.slice(0, 7));
    button.type = "button";
    button.title = part;
    button.addEventListener("click", () => openObject(part));
    box.append(button);
  }
  return box;
}

function showFile({ path, state, kind, text }) {
  const file = make("details");
  if (path.startsWith(".git/objects/")) file.id = `o${path.slice(13).replace("/", "")}`;
  file.open = state !== "same" && path !== ".git/config";
  const summary = make("summary");
  summary.append(make("span", shorten(path), "path"));
  if (kind !== "file") summary.append(" ", make("span", kind, "kind"));
  if (state !== "same") summary.append(" ", make("mark", state));
  file.append(summary, showContent(text));
  return file;
}

function showFiles({ files, gone }) {
  const box = $("#files");
  box.replaceChildren();
  const inside = (file) => file.path.startsWith(".git/");

  const yours = files.filter((file) => !inside(file));
  box.append(make("h3", "Your files"), ...yours.map(showFile));
  if (!yours.length) box.append(make("p", "Nothing yet"));
  if (gone.length) box.append(make("p", `Removed: ${gone.join(", ")}`));

  // What just appeared comes first.
  const order = ["new", "changed", "same"];
  const kept = files.filter(inside);
  kept.sort((a, b) => order.indexOf(a.state) - order.indexOf(b.state));
  box.append(make("h3", "Inside .git"), ...kept.map(showFile));
}

function show(number, moved) {
  current = Math.min(Math.max(number, 1), items.length);
  const step = SESSION.steps[current - 1];
  const item = items[current - 1];
  for (const other of items) {
    other.classList.toggle("current", other === item);
    other.querySelector("h2 a").removeAttribute("aria-current");
  }
  item.querySelector("h2 a").setAttribute("aria-current", "step");
  markLines(step);
  listCalls(step);
  showFiles(step);
  item.append($("#move"), $("#ran"));
  $("#move").hidden = false;
  $("#back").disabled = current === 1;
  $("#next").disabled = current === items.length;
  if (!moved) return;
  if (!wide.matches) {
    item.scrollIntoView({ block: "start" });
    return;
  }
  $(".steps").scrollTo({ top: Math.max(0, item.offsetTop - 12) });
  $(".folder").scrollTo({ top: 0 });
  const command = step.typed.at(-1).line.split(" ")[1];
  if (step.lines.length) goToLine(SESSION.names[command] + 8);
}

const fromAddress = () => Number(location.hash.match(/^#step-(\d+)$/)?.[1]) || 0;

function moveTo(number) {
  history.pushState(null, "", `#step-${number}`);
  show(number, true);
  items[current - 1].querySelector("h2 a").focus({ preventScroll: true });
}

for (const [index, item] of items.entries()) {
  item.querySelector("h2 a").addEventListener("click", (event) => {
    event.preventDefault();
    moveTo(index + 1);
  });
}
$("#back").addEventListener("click", () => moveTo(current - 1));
$("#next").addEventListener("click", () => moveTo(current + 1));
addEventListener("popstate", () => show(fromAddress() || 1, true));

document.documentElement.classList.add("live");
show(fromAddress() || 1, fromAddress() > 0);
