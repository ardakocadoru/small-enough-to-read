import { LIT } from "./lit.js";

const lines = document.querySelectorAll(".small span");
const buttons = document.querySelectorAll("[data-command]");

function mark(command) {
  const ran = new Set(LIT[command]);
  lines.forEach((line, index) => line.classList.toggle("ran", ran.has(index + 1)));
  for (const button of buttons) {
    button.setAttribute("aria-pressed", String(button.dataset.command === command));
  }
  document.querySelector("#count").textContent = `${ran.size} of ${lines.length} lines ran`;
}

for (const button of buttons) {
  button.addEventListener("click", () => mark(button.dataset.command));
}
mark("commit");
