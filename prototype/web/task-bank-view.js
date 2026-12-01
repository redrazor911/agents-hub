import { html, topicById } from "./views.js";

const groups = {
  main: "Основной",
  easy: "Облегчённые задачи",
  hard: "Усложнённые задачи",
};

function archiveUpload() {
  return `<form class="panel stack" data-form="taskArchive">
    <h2>Загрузка комплекта</h2>
    <label class="field">ZIP с задачами
      <input type="file" name="archive" accept=".zip,application/zip" required>
    </label>
    <div class="actions"><button type="submit">Проверить ZIP</button></div>
    <p class="hint">В каждой папке нужны zadacha.md, стартовый файл и папка tests с парами .in и .out.</p>
  </form>`;
}

function taskList(bank, selected) {
  return `<section class="panel stack"><h2>Черновики в банке</h2>
    ${Object.entries(groups).map(([id, label]) => {
      const tasks = bank.filter(task => task.category === id);
      return `<div class="stack"><h3>${html(label)}</h3><div class="record-list">
        ${tasks.map(task => `<button type="button" class="record" data-action="openBankTask" data-id="${html(task.id)}" aria-pressed="${selected === task.id}">
          <strong>${html(task.title)}</strong><span>${html(task.id)}</span>
        </button>`).join("") || '<p class="hint">Задач пока нет.</p>'}
      </div></div>`;
    }).join("")}
  </section>`;
}

function statementMarkup(statement) {
  const codeBlock = /^ {0,3}(?:`{3,}|~{3,})[^\n]*\n([\s\S]*?)^ {0,3}(?:`{3,}|~{3,})[ \t]*$/gm;
  return statement.split(codeBlock).map((chunk, index) => {
    const safe = html(chunk);
    if (index % 2) return `<pre class="task-code">${"\n"}${safe}</pre>`;
    return `<div class="prose">${safe.trim()
      .replace(/^## (.+)$/gm, "<strong>$1</strong>")
      .replace(/\*\*([^\n*]+)\*\*/g, "<strong>$1</strong>")}</div>`;
  }).join("");
}

function testList(candidate) {
  const count = candidate.pairs.length;
  const label = { one: "пара", few: "пары", many: "пар" }[new Intl.PluralRules("ru").select(count)];
  return `<details><summary>Файлы проверяющего · ${count} ${label}</summary>
    <ul class="task-pairs">
      ${candidate.pairs.map(pair => `<li><code>${html(pair.input)}</code> <span aria-hidden="true">↔</span> <code>${html(pair.output)}</code></li>`).join("")}
    </ul>
  </details>`;
}

function pupilPreview(task) {
  return `<section class="task-preview stack">
    <div class="panel-heading"><h3>Предпросмотр для ученика</h3></div>
    ${task.statement ? statementMarkup(task.statement) : '<p class="hint">Условие появится после исправления карточки.</p>'}
    ${task.starter ? `<details open><summary>Стартовый код · ${html(task.starter_name)}</summary>
      <pre class="task-code">${"\n"}${html(task.starter)}</pre>
    </details>` : ""}
  </section>`;
}

function taskReport(task, upload, ui) {
  const pending = !task.category;
  return `<section class="panel stack">
    <div class="panel-heading">
      <h2>${html(task.title)}</h2>
      <span class="chip ${task.issues.length ? "amber" : "green"}">${task.issues.length ? "Есть ошибки" : pending ? "Комплект проверен" : "Черновик"}</span>
    </div>
    <p class="hint">${html([task.id, task.version, task.task_type].filter(Boolean).join(" · "))}</p>
    ${task.issues.length ? `<ul class="task-issues" aria-label="Ошибки комплекта">
      ${task.issues.map(issue => `<li>${html(issue)}</li>`).join("")}
    </ul>` : '<p class="hint">Карточка, стартовый код и пары тестов прошли проверку файлов.</p>'}
    ${task.pairs.length ? testList(task) : ""}
    ${pupilPreview(task)}
    ${pending && !task.issues.length ? `<form class="stack" data-form="saveBankTask">
      <input type="hidden" name="candidate" value="${html(task.key)}">
      <input type="hidden" name="upload" value="${html(upload.id)}">
      <label class="field">Куда добавить
        <select name="category">${Object.entries(groups).map(([key, label]) => `<option value="${key}" ${ui.taskCategory === key ? "selected" : ""}>${html(label)}</option>`).join("")}</select>
      </label>
      <div class="actions"><button type="submit">Добавить в банк</button></div>
    </form>` : ""}
    ${task.category ? `<p class="hint">${html(groups[task.category])} · ${html(task.source)} · ${html(task.date)}</p>` : ""}
  </section>`;
}

export function taskBankView(data, ui) {
  const topic = topicById(data, ui.topic);
  const upload = data.task_imports[topic.id];
  const bank = data.task_bank[topic.id] ?? [];
  const candidate = upload?.tasks.find(task => task.key === ui.taskCandidate) ?? upload?.tasks[0];
  const saved = bank.find(task => task.id === ui.bankTask);
  const active = saved ?? candidate ?? bank[0];
  return `<header class="page-title"><h1>Банк задач</h1><p>Загружай готовые комплекты, проверяй их и добавляй к теме.</p></header>
  <section class="panel">
    <label class="field">Тема
      <select data-pick="topic">${data.topics.map(item => `<option value="${html(item.id)}" ${item.id === topic.id ? "selected" : ""}>${html(item.title)}</option>`).join("")}</select>
    </label>
  </section>
  <div class="split task-bank-layout">
    <div class="stack">
      ${archiveUpload()}
      ${upload?.tasks.length ? `<section class="panel stack">
        <h2>Задачи в ZIP</h2>
        <p class="hint">${html(upload.filename)}</p>
        <label class="field">Выбрать комплект
          <select data-pick="taskCandidate">
            ${upload.tasks.map(task => `<option value="${html(task.key)}" ${task.key === candidate.key ? "selected" : ""}>${html(task.title)}${task.issues.length ? " · есть ошибки" : ""}</option>`).join("")}
          </select>
        </label>
        ${saved ? '<div class="actions"><button type="button" class="secondary" data-action="openImportedTask">К проверке архива</button></div>' : ""}
      </section>` : ""}
      ${taskList(bank, active?.id)}
    </div>
    ${active ? taskReport(active, upload, ui) : '<section class="panel"><h2>Предпросмотр задачи</h2><p class="hint">Загрузи ZIP, чтобы проверить комплект.</p></section>'}
  </div>`;
}
