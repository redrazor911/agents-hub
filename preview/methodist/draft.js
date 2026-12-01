const storageKey = "methodist.prototype.while-theory.draft";
const editor = document.getElementById("editor");
const theory = document.getElementById("theory");
const save = document.getElementById("save");
const state = document.getElementById("save-state");
const previewText = document.getElementById("preview-text");
const previewEmpty = document.getElementById("preview-empty");

function showDraft(text) {
  theory.value = text;
  previewText.textContent = text || "Черновик пуст.";
  previewText.hidden = false;
  previewEmpty.hidden = true;
}

function showStatus(message, isError = false) {
  state.toggleAttribute("data-error", isError);
  state.textContent = message;
}

try {
  const draft = localStorage.getItem(storageKey);
  if (draft !== null) {
    showDraft(draft);
  }
} catch {
  showStatus("Не удалось открыть черновик из хранилища браузера.", true);
}

let savedText = theory.value;
theory.addEventListener("input", () => {
  const message = theory.value === savedText ? "" : "Есть несохранённые изменения.";
  if (!state.hasAttribute("data-error") && state.textContent !== message) {
    showStatus(message);
  }
});

editor.addEventListener("submit", (event) => {
  event.preventDefault();
  const text = theory.value;
  try {
    localStorage.setItem(storageKey, text);
  } catch {
    showStatus("Не удалось сохранить черновик. Попробуй ещё раз.", true);
    return;
  }

  savedText = text;
  showDraft(text);
  showStatus("Черновик сохранён.");
});

save.disabled = false;
