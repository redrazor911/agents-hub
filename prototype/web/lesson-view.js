import { html, topicById } from "./views.js";

const fileLabels = [
  ["scenariy-", "Сценарий штурмана"],
  ["kompetentsiya-", "Компетенция"],
  ["konspekt-", "Конспект"],
  ["mikroteoria-", "Микротеория"],
  ["razmetka-", "Разметка"],
  ["klaster-", "Кластер"],
];

function sourceView(current) {
  const source = current?.source;
  return `<form class="panel stack" data-form="lessonSource">
    <h2>Методичка</h2>
    ${source ? `<details><summary>${html(source.name)}</summary>
      <ol class="source-sections">${source.sections.map(label => `<li>${html(label)}</li>`).join("")}</ol></details>` : ""}
    <label class="field">${source ? "Заменить файл" : "Файл методички"}
      <input type="file" name="source" accept=".txt,.md,.docx,.pdf" required>
    </label>
    <div class="actions"><button type="submit" class="secondary">Загрузить методичку</button></div>
    <p class="hint">TXT, MD, DOCX и PDF с текстом · до 2 МБ</p>
  </form>`;
}

function discussion(current, model) {
  return `<section class="panel stack">
    <div class="panel-heading"><h2>Диалог</h2><span class="chip">${model ? "Локальная модель" : "Сборка по разделам"}</span></div>
    ${current?.messages.length ? `<div class="lesson-messages" aria-label="Сообщения">
      ${current.messages.map(message => `<article class="lesson-message ${message.role === "user" ? "from-methodist" : ""}">
        <strong>${message.role === "user" ? "Ты" : "Помощник"}</strong><p class="prose">${html(message.text)}</p>
      </article>`).join("")}</div>` : `<p class="hint">${model ? "Объясни помощнику, чему должен научиться ученик."
      : "Можно выбрать разделы, убрать лишний раздел или попросить сделать урок короче."}</p>`}
    ${current?.source ? `<form class="stack" data-form="lessonTalk">
      <label class="field">Указание помощнику
        <textarea name="message" rows="3" maxlength="2000" required placeholder="Например, возьми разделы 1 и 2"></textarea>
      </label>
      <div class="actions">
        <button type="submit">Отправить</button>
        ${current.draft ? "" : '<button type="button" class="secondary" data-action="buildLesson">Собрать первый черновик</button>'}
      </div>
    </form>` : '<p class="hint">Загрузи методичку для этой темы, чтобы начать.</p>'}
  </section>`;
}

function draftView(current, topic, ui) {
  const draft = current?.draft;
  const approved = current?.approved;
  const identical = draft && draft.digest === approved?.digest;
  if (!draft && !approved) {
    return '<section class="panel stack"><h2>Комплект урока</h2><p class="hint">После сборки здесь появятся файлы для проверки.</p></section>';
  }
  const shown = draft ?? approved;
  const available = fileLabels.map(([prefix, label]) => [
    Object.keys(shown.files).find(name => name.startsWith(prefix)), label,
  ]);
  const selected = available.find(([name]) => name === ui.lessonFile) ?? available[0];
  return `<section class="panel stack">
    <div class="panel-heading">
      <h2>Комплект урока</h2>
      <span class="chip ${identical || !draft ? "green" : "amber"}">${identical || !draft ? "Одобрен" : "Черновик"}</span>
    </div>
    ${draft?.issues.length ? `<ul>${draft.issues.map(issue => `<li>${html(issue)}</li>`).join("")}</ul>` :
      '<p class="hint">Локальная проверка связей, заголовков и номеров узлов пройдена.</p>'}
    <label class="field">Файл для проверки
      <select data-pick="lessonFile">
        ${available.map(([name, label]) => `<option value="${html(name)}" ${name === selected[0] ? "selected" : ""}>${html(label)}</option>`).join("")}
      </select>
    </label>
    <p class="hint filename">${html(selected[0])}</p>
    <pre class="lesson-file" tabindex="0" aria-label="Содержимое файла">${"\n"}${html(shown.files[selected[0]])}</pre>
    <div class="actions">
      ${draft && !identical ? `<button data-action="approveLesson" ${draft.issues.length ? "disabled" : ""}>Одобрить черновик</button>` : ""}
      ${approved ? `<a class="download-link" href="/api/lesson/export?topic=${encodeURIComponent(topic.id)}&digest=${encodeURIComponent(approved.digest)}">Скачать одобренный ZIP</a>` : ""}
    </div>
    ${approved ? `<p class="hint">Одобрена редакция ${approved.revision} · ${html(approved.by)} · ${html(approved.date)}</p>` : ""}
  </section>`;
}

export function lessonView(data, ui, account) {
  const topic = topicById(data, ui.topic);
  const current = data.lesson_assistants[topic.id];
  const model = account.lesson_mode === "model";
  return `<header class="page-title">
    <h1>Помощник методиста</h1>
    <p>Подготовь и проверь локальный комплект урока по методичке.</p>
  </header>
  <section class="panel">
    <label class="field" for="lesson-topic">Тема
      <select id="lesson-topic" data-pick="topic">
        ${data.topics.map(item => `<option value="${html(item.id)}" ${item.id === topic.id ? "selected" : ""}>${html(item.title)}</option>`).join("")}
      </select>
    </label>
  </section>
  <div class="split lesson-layout">
    <div class="stack">${sourceView(current)}${discussion(current, model)}</div>
    ${draftView(current, topic, ui)}
  </div>`;
}
