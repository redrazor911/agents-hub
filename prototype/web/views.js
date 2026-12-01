export const types = { theory: "Теория", task: "Задача", sequence: "Порядок тем" };
export const conditions = {
  none: "Без условия",
  theory: "Прочитана теория предыдущей темы",
  task: "Выполнена задача предыдущей темы",
};
const metrics = {
  first: "Доля решений с первой попытки",
  completed: "Доля решивших",
  hints: "Среднее число подсказок",
};
const entities = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

export function html(value) {
  return String(value ?? "").replace(/[&<>"']/g, character => entities[character]);
}

function options(items, selected) {
  return items.map(([value, label]) =>
    `<option value="${html(value)}" ${String(value) === String(selected) ? "selected" : ""}>${html(label)}</option>`
  ).join("");
}

function select(name, label, items, selected, attrs = "") {
  return `<label class="field">${html(label)}
    <select name="${html(name)}" ${attrs}>${options(items, selected)}</select>
  </label>`;
}

function dateField(name, label, value = "", required = false) {
  return `<label class="field">${html(label)}
    <input type="date" name="${name}" value="${html(value)}" ${required ? "required" : ""}>
  </label>`;
}

function area(name, label, value = "", rows = 3) {
  return `<label class="field">${html(label)}
    <textarea name="${name}" rows="${rows}" maxlength="2000" required>${"\n"}${html(value)}</textarea>
  </label>`;
}

function introduction(title, description) {
  return `<header class="page-title"><h1>${html(title)}</h1><p>${html(description)}</p></header>`;
}

function chip(text, tone = "") {
  return `<span class="chip ${tone}">${html(text)}</span>`;
}

function body(text) {
  return `<p class="prose">${html(text)}</p>`;
}

function topicPairs(data) {
  return data.topics.map(topic => [topic.id, topic.title]);
}

export function topicById(data, id) {
  return data.topics.find(topic => topic.id === id) ?? data.topics[0];
}

function versions(topic, kind) {
  return [...topic.materials[kind].versions].reverse();
}

export function loginView(account) {
  const message = account ? `<section class="panel locked">
    <h2>Доступ к кабинету закрыт</h2>
    <p>Руководитель может выдать доступ учётной записи «${html(account.name)}».</p>
    <div class="actions">
      <button data-action="refresh">Проверить доступ</button>
      <button class="secondary" data-action="logout">Выбрать другую учётную запись</button>
    </div>
  </section>` : `<div class="accounts">
    ${[
      ["methodist", "Методист", "Редактор, аналитика и методические решения"],
      ["leader", "Руководитель", "Обзор программы и управление доступом"],
      ["student", "Ученик", "Опубликованные материалы и переходы между темами"],
      ["guest", "Новый методист", "Проверка выдачи и отзыва доступа"],
    ].map(([id, label, description]) => `<button class="account-card" data-account="${id}">
      <strong>${label}</strong><span>${description}</span><span class="account-entry">Войти →</span>
    </button>`).join("")}
  </div>`;
  return `<main id="content" class="login" tabindex="-1">
    <span class="brand-mark" aria-hidden="true">М</span>
    ${introduction("Кабинет методиста", "Локальный прототип на вымышленных данных")}
    ${message}
  </main>`;
}

export function shell(account, page, view) {
  const nav = {
    methodist: [["materials", "Материалы"], ["lesson", "Помощник"], ["tasks", "Банк задач"], ["analytics", "Аналитика"], ["decisions", "Решения"], ["sequence", "Порядок тем"]],
    leader: [["overview", "Обзор программы"], ["access", "Доступ"]],
    student: [["lessons", "Учебные темы"]],
  };
  return `<header class="topbar">
    <div class="topbar-inner">
      <div class="brand"><span class="brand-mark" aria-hidden="true">М</span>Кабинет методиста</div>
      <div class="identity"><span>${html(account.name)}</span><button class="secondary small" data-action="logout">Выйти</button></div>
    </div>
  </header>
  <div class="workspace">
    <aside class="sidebar">
      <nav aria-label="Разделы кабинета">
        ${nav[account.role].map(([id, label]) => `<button data-page="${id}" ${id === page ? 'aria-current="page"' : ""}>${label}</button>`).join("")}
      </nav>
      <p>Вымышленные данные</p>
    </aside>
    <main id="content" class="content" tabindex="-1">${view}</main>
  </div>`;
}

export function materialsView(data, ui) {
  const topic = topicById(data, ui.topic);
  const kind = ui.kind;
  const material = topic.materials[kind];
  const draft = material.draft;
  const active = material.versions.at(-1);
  const revision = material.revision;
  const canPublish = Boolean(draft?.text.trim());
  const status = active ? `В тренажёре · v${active.number}` : "Готовится к публикации";
  return `${introduction("Учебные материалы", "Редактируй теорию и задачи, проверяй черновики и управляй публикациями.")}
    <div class="filters panel">
      ${select("topic", "Тема", topicPairs(data), topic.id, 'data-pick="topic"')}
      ${select("material", "Материал", [["theory", "Теория"], ["task", "Задача"]], kind, 'data-pick="kind"')}
      <button class="secondary" data-page="lesson">Помощник по этой теме</button>
    </div>
    <div class="split">
      <form class="panel stack" data-form="saveDraft">
        <div class="panel-heading"><h2>Редактор</h2>${chip(draft ? "Есть черновик" : status, active && !draft ? "green" : "amber")}</div>
        <label class="field" for="material-text">${html(types[kind])} · ${html(topic.title)}</label>
        <textarea id="material-text" name="text" rows="10" maxlength="16000">${"\n"}${html(draft?.text ?? active?.text ?? "")}</textarea>
        <label class="upload">Загрузить текст (.txt, .md)<input type="file" data-upload accept=".txt,.md,text/plain,text/markdown"></label>
        <div class="actions">
          <button type="submit">Сохранить черновик</button>
          <button type="button" class="secondary" data-action="publishDraft" ${canPublish ? "" : "disabled"}>Опубликовать</button>
        </div>
        <p class="hint" id="editor-hint">${draft ? "Публикация создаст новую редакцию из сохранённого черновика." : "Сохрани черновик для предпросмотра и публикации."}</p>
        <input type="hidden" name="revision" value="${revision}">
      </form>
      <section class="panel stack">
        <div class="panel-heading"><h2>Предпросмотр</h2>${draft ? chip("Черновик", "amber") : ""}</div>
        ${draft ? body(draft.text || "Черновик пуст.") : '<p class="hint">Здесь появится сохранённый черновик.</p>'}
        ${active ? `<details class="published">
          <summary>Текущий текст для ученика · v${active.number}</summary>
          ${body(active.text)}
        </details>` : ""}
      </section>
    </div>
    <section class="panel stack">
      <h2>История редакций</h2>
      ${versions(topic, kind).map(version => `<div class="history-row">
        <details>
          <summary>Версия ${version.number} · ${html(version.date)} ${version.source ? `· из v${version.source}` : ""}</summary>
          ${body(version.text)}
        </details>
        ${version.number === active.number ? chip("Действующая", "green") : `<button class="secondary small" data-action="restoreVersion" data-version="${version.number}">В черновик</button>`}
      </div>`).join("") || '<p class="hint">Первая публикация создаст редакцию v1.</p>'}
    </section>`;
}

function sampleOf(items) {
  return {
    total: items.length,
    completed: items.filter(item => item.solved).length,
    first: items.filter(item => item.solved && item.attempts === 1).length,
    hints: items.reduce((sum, item) => sum + item.hints, 0),
    attempts: items.reduce((sum, item) => sum + item.attempts, 0),
    usedHints: items.filter(item => item.hints > 0).length,
  };
}

function episodeCount(count) {
  const number = new Intl.PluralRules("ru").select(count);
  const label = { one: "эпизод", few: "эпизода", many: "эпизодов" }[number];
  return `${count} ${label}`;
}

function metricValue(metric, sample) {
  if (!sample?.total) return "—";
  if (metric === metrics.hints) return (sample.hints / sample.total).toLocaleString("ru", { maximumFractionDigits: 1 });
  return `${Math.round((metric === metrics.first ? sample.first : sample.completed) * 100 / sample.total)}%`;
}

function stat(label, value) {
  return `<div class="stat panel"><span>${html(label)}</span><strong>${html(value)}</strong></div>`;
}

function episodeDetails(data, episode) {
  if (!episode) return '<section class="panel"><h2>Учебный эпизод</h2><p class="hint">Выбери эпизод из списка.</p></section>';
  const topic = topicById(data, episode.topic);
  return `<section class="panel stack">
    <div class="panel-heading"><h2>Эпизод ${episode.id}</h2>${chip(episode.solved ? "Решено" : "Затруднение", episode.solved ? "green" : "amber")}</div>
    <p class="hint">${html(topic.title)} · ${html(data.groups[episode.group])} · ${html(episode.date)}</p>
    <dl class="facts">
      <div><dt>Попытки</dt><dd>${episode.attempts}</dd></div>
      <div><dt>Подсказки</dt><dd>${episode.hints}</dd></div>
      <div><dt>${html(types[episode.material])}</dt><dd>v${episode.version}</dd></div>
    </dl>
    <div><h3>Что произошло</h3>${body(episode.note)}</div>
    <div class="actions">
      <button data-action="startDecision" data-id="${episode.id}">Записать решение</button>
      <button class="secondary" data-action="openMaterial" data-topic="${html(topic.id)}" data-kind="${html(episode.material)}">Открыть материал</button>
    </div>
  </section>`;
}

function today() {
  const date = new Date();
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

function episodeForm(data, filter) {
  const choices = data.topics.flatMap(topic => ["theory", "task"].flatMap(kind =>
    versions(topic, kind).map(version => [
      `${topic.id}|${kind}|${version.number}`, `${topic.title} · ${types[kind]} · v${version.number}`,
    ])
  ));
  const topic = topicById(data, filter.topic || "loops");
  const kind = filter.material || "theory";
  const current = topic.materials[kind].versions.at(-1);
  const target = current ? `${topic.id}|${kind}|${current.number}` : choices[0]?.[0];
  return `<form class="panel stack" data-form="addEpisode">
    <div class="panel-heading"><h2>Тестовый учебный эпизод</h2><button type="button" class="secondary small" data-action="toggleEpisodeForm">Закрыть</button></div>
    <div class="form-grid">
      ${select("target", "Тема и редакция", choices, target)}
      ${select("group", "Группа", Object.entries(data.groups), filter.group)}
      ${dateField("date", "Дата", today(), true)}
      ${select("solved", "Итог", [["yes", "Решено"], ["no", "Затруднение"]], "yes")}
      <label class="field">Попытки<input name="attempts" type="number" min="1" max="100" value="1" required></label>
      <label class="field">Подсказки<input name="hints" type="number" min="0" max="100" value="0" required></label>
    </div>
    ${area("note", "Что произошло")}
    <div class="actions"><button type="submit">Добавить эпизод</button></div>
  </form>`;
}

function comparison(data, items) {
  const groups = Object.entries(data.groups);
  const rows = data.topics.flatMap(topic => groups.flatMap(([group, label]) => {
    const sample = sampleOf(items.filter(item => item.topic === topic.id && item.group === group));
    if (!sample.total) return [];
    const attempts = (sample.attempts / sample.total).toLocaleString("ru", { maximumFractionDigits: 1 });
    return [`<tr>
      <th scope="row"><button class="secondary small" data-action="openSlice" data-topic="${html(topic.id)}" data-id="${html(group)}">${html(topic.title)} · ${html(label)}</button></th>
      <td>${sample.total}</td><td>${metricValue(metrics.completed, sample)}</td><td>${attempts}</td>
      <td>${Math.round(sample.usedHints * 100 / sample.total)}%</td>
    </tr>`];
  }));
  if (!rows.length) return "";
  return `<section class="panel stack">
    <h2>Сравнение тем и групп</h2>
    <div class="table-area" tabindex="0" role="region" aria-label="Срезы по темам и группам">
      <table><thead><tr><th scope="col">Тема и группа</th><th scope="col">Эпизоды</th><th scope="col">Решили</th>
        <th scope="col">Попыток в среднем</th><th scope="col">Брали подсказку</th></tr>
        <tbody>${rows.join("")}</tbody>
      </table>
    </div>
  </section>`;
}

export function analyticsView(data, ui) {
  const filter = ui.filters;
  const items = data.episodes.filter(episode =>
    (!filter.topic || episode.topic === filter.topic) &&
    (!filter.group || episode.group === filter.group) &&
    (!filter.material || episode.material === filter.material) &&
    (!filter.version || String(episode.version) === filter.version) &&
    (!filter.from || episode.date >= filter.from) && (!filter.to || episode.date <= filter.to)
  ).sort((a, b) => b.date.localeCompare(a.date) || b.id - a.id);
  const seenVersions = [...new Set(data.episodes.map(item => item.version))].sort((a, b) => a - b);
  const sample = sampleOf(items);
  const episode = items.find(item => item.id === ui.episode);
  const dates = items.map(item => item.date).sort();
  return `${introduction("Аналитика обучения", "Найди повторяющееся затруднение и проверь его на конкретном эпизоде.")}
    <section class="panel filters">
      ${select("topic", "Тема", [["", "Все темы"], ...topicPairs(data)], filter.topic, 'data-filter="topic"')}
      ${select("group", "Группа", [["", "Все группы"], ...Object.entries(data.groups)], filter.group, 'data-filter="group"')}
      ${select("material", "Материал", [["", "Все материалы"], ["theory", "Теория"], ["task", "Задача"]], filter.material, 'data-filter="material"')}
      ${select("version", "Редакция", [["", "Все редакции"], ...seenVersions.map(n => [n, `v${n}`])], filter.version, 'data-filter="version"')}
      ${dateField("from", "С", filter.from)}
      ${dateField("to", "По", filter.to)}
    </section>
    <div class="stats">
      ${stat("Учебные эпизоды", sample.total)}
      ${stat("Решили задачу", metricValue(metrics.completed, sample))}
      ${stat("С первой попытки", metricValue(metrics.first, sample))}
      ${stat("Подсказок на эпизод", metricValue(metrics.hints, sample))}
    </div>
    <div class="analytics-meta">
      <p class="hint">Источник — тестовые учебные эпизоды${dates.length ? ` · ${html(dates[0])} — ${html(dates.at(-1))}` : ""}.</p>
      ${ui.episodeForm ? "" : '<button class="secondary" data-action="toggleEpisodeForm">Добавить тестовый эпизод</button>'}
    </div>
    ${ui.episodeForm ? episodeForm(data, filter) : ""}
    ${comparison(data, items)}
    <div class="split analytics-grid">
      <section class="panel stack">
        <h2 id="episode-list" tabindex="-1">Учебные эпизоды</h2>
        <div class="record-list">
          ${items.map(item => `<button class="record" data-action="openEpisode" data-id="${item.id}" aria-pressed="${item.id === episode?.id}">
            <strong>${html(topicById(data, item.topic).title)} · №${item.id}</strong>
            <span>${html(data.groups[item.group])} · ${html(item.date)} · ${item.solved ? "Решено" : "Затруднение"}</span>
          </button>`).join("") || '<p class="hint">По выбранным фильтрам эпизодов нет.</p>'}
        </div>
      </section>
      ${episodeDetails(data, episode)}
    </div>`;
}

function decisionTarget(decision) {
  return `${types[decision.target.kind]} · v${decision.target.version}`;
}

function decisionForm(data, episode) {
  const topic = topicById(data, episode.topic);
  const targets = ["theory", "task"].flatMap(kind => versions(topic, kind).map(version =>
    [`${kind}|${version.number}`, `${types[kind]} · v${version.number}`]
  ));
  targets.push([`sequence|${data.sequence_revision}`, `Порядок тем · v${data.sequence_revision}`]);
  return `<form class="panel stack" data-form="addDecision">
    <div class="panel-heading"><h2>Новое решение</h2><button type="button" class="secondary small" data-action="cancelDecision">Закрыть</button></div>
    <p class="hint">Эпизод ${episode.id} · ${html(topic.title)} · ${html(data.groups[episode.group])}</p>
    ${area("observation", "Наблюдение", episode.note)}
    ${area("hypothesis", "Гипотеза")}
    ${area("plannedAction", "Что меняем")}
    <div class="form-grid">
      ${select("target", "Связать с версией", targets, `${episode.material}|${episode.version}`)}
      ${select("metric", "Показатель", Object.entries(metrics), "first")}
      ${dateField("from", "Начало проверки", today(), true)}
      ${dateField("to", "Конец проверки", today(), true)}
    </div>
    <div class="actions"><button type="submit">Записать решение</button></div>
  </form>`;
}

function effectForm(data, decision, topic) {
  const kind = decision.target.kind;
  const targets = kind === "sequence"
    ? Array.from({length: data.sequence_revision}, (_, index) => [data.sequence_revision - index, `v${data.sequence_revision - index}`])
    : versions(topic, kind).map(version => [version.number, `v${version.number}`]);
  return `<form class="stack" data-form="recordEffect">
    <h3>Проверка эффекта</h3>
    <p class="hint">Показатель · ${html(decision.metric)}</p>
    <div class="form-grid">
      ${select("version", "Проверенная версия", targets, decision.checked_version ?? targets[0][0])}
      ${select("group", "Группа", Object.entries(data.groups), decision.group)}
      ${dateField("from", "С", decision.from || today(), true)}
      ${dateField("to", "По", decision.to || today(), true)}
    </div>
    ${area("result", "Вывод", decision.result)}
    <div class="actions"><button type="submit">Сохранить результат</button></div>
  </form>`;
}

function decisionDetails(data, decision) {
  if (!decision) return '<section class="panel"><h2>Методическое решение</h2><p class="hint">Выбери запись из списка или начни с учебного эпизода.</p></section>';
  const episode = data.episodes.find(item => item.id === decision.episode);
  const topic = topicById(data, episode.topic);
  return `<section class="panel stack">
    <div class="panel-heading"><h2>Решение ${decision.id}</h2>${chip(decision.result ? "Проверено" : "Проверка запланирована", decision.result ? "green" : "amber")}</div>
    <p class="hint">${html(topic.title)} · ${html(decisionTarget(decision))}</p>
    <div><h3>Наблюдение</h3>${body(decision.observation)}</div>
    <div><h3>Гипотеза</h3>${body(decision.hypothesis)}</div>
    <div><h3>Действие</h3>${body(decision.action)}</div>
    <div class="actions">
      <button class="secondary small" data-action="showEvidence" data-id="${episode.id}">Открыть исходный эпизод</button>
      <button class="secondary small" ${decision.target.kind === "sequence" ? 'data-page="sequence"' : `data-action="openMaterial" data-topic="${html(topic.id)}" data-kind="${html(decision.target.kind)}"`}>Открыть ${decision.target.kind === "sequence" ? "порядок тем" : "материал"}</button>
    </div>
    ${decision.result ? `<div class="result"><strong>${html(metricValue(decision.metric, decision.sample))} · ${html(episodeCount(decision.sample?.total ?? 0))}</strong>
      <p>${html(data.groups[decision.group])} · v${decision.checked_version} · ${html(decision.from)} — ${html(decision.to)}</p>${body(decision.result)}</div>` : ""}
    ${effectForm(data, decision, topic)}
  </section>`;
}

export function decisionsView(data, ui) {
  const selected = data.decisions.find(decision => decision.id === ui.decision);
  const source = data.episodes.find(episode => episode.id === ui.newDecision);
  return `${introduction("Методические решения", "Свяжи наблюдение с правкой и зафиксируй результат проверки.")}
    <div class="split analytics-grid">
      <section class="panel stack">
        <h2>Журнал решений</h2>
        <div class="record-list">
          ${[...data.decisions].reverse().map(item => `<button class="record" data-action="openDecision" data-id="${item.id}" aria-pressed="${!source && item.id === selected?.id}">
            <strong>Решение ${item.id} · ${item.result ? "Проверено" : "Открыто"}</strong><span>${html(item.action)}</span>
          </button>`).join("")}
        </div>
        <div class="actions"><button class="secondary" data-page="analytics">Выбрать учебный эпизод</button></div>
      </section>
      ${source ? decisionForm(data, source) : decisionDetails(data, selected)}
    </div>`;
}

function newTopicForm(ordered, savePending) {
  const positions = ordered.map(([, label], index) => [index + 1, `Перед темой ${label}`]);
  positions.push([ordered.length + 1, `${ordered.length + 1}. В конце списка`]);
  return `<form class="panel stack" data-form="createTopic">
    <h2>Новая тема</h2>
    <label class="field" for="topic-title">Название темы
      <input id="topic-title" name="title" required maxlength="100">
    </label>
    ${select("position", "Место в списке", positions, ordered.length + 1)}
    <fieldset class="relation-options">
      <legend>Обязательные темы</legend>
      ${ordered.map(([id, label]) => `<label class="check-option">
        <input type="checkbox" name="prerequisites" value="${html(id)}">
        <span>${html(label)}</span>
      </label>`).join("")}
    </fieldset>
    ${savePending ? '<p class="hint">При создании сохранятся также правки порядка и связей, сделанные в этом разделе.</p>' : ""}
    <div class="actions">
      <button type="submit">Создать тему</button>
      <button class="secondary" type="button" data-action="toggleTopicForm">Отмена</button>
    </div>
  </form>`;
}

export function sequenceView(data, ui) {
  const selected = ui.order.find(item => item.id === ui.relationTopic) ?? ui.order[0];
  const ordered = ui.order.map(({id}, index) => [id, `${index + 1}. ${topicById(data, id).title}`]);
  const header = introduction("Порядок тем", "Создавай темы и настраивай порядок и условия их открытия.");
  if (ui.topicForm) {
    const savePending = ui.order.some((item, index) => {
      const saved = data.topics[index];
      return saved.id !== item.id || saved.condition !== item.condition ||
        JSON.stringify(saved.prerequisites) !== JSON.stringify(item.prerequisites);
    });
    return header + newTopicForm(ordered, savePending);
  }
  return `${header}
    <form class="panel stack" data-form="saveSequence">
      <div class="panel-heading"><h2>Основы Python</h2><div class="actions">
        ${chip(`Редакция порядка · v${data.sequence_revision}`)}
        <button type="button" data-action="toggleTopicForm">Новая тема</button>
      </div></div>
      <ol class="sequence">
        ${ui.order.map((item, index) => {
          const topic = topicById(data, item.id);
          return `<li>
            <div class="sequence-topic"><strong>${index + 1}. ${html(topic.title)}</strong>
              ${index === 0 ? '<p class="hint">У первой темы нет предыдущей.</p>' : select("condition", "Условие по предыдущей теме", Object.entries(conditions), item.condition, `data-condition="${html(item.id)}"`)}
            </div>
            <div class="actions">
              <button class="secondary small" type="button" data-action="moveTopic" data-index="${index}" data-step="-1" aria-label="Выше: ${html(topic.title)}" ${index === 0 ? "disabled" : ""}>↑</button>
              <button class="secondary small" type="button" data-action="moveTopic" data-index="${index}" data-step="1" aria-label="Ниже: ${html(topic.title)}" ${index === ui.order.length - 1 ? "disabled" : ""}>↓</button>
            </div>
          </li>`;
        }).join("")}
      </ol>
      <section class="relation-settings stack" aria-labelledby="relations-title">
        <h2 id="relations-title">Связи тем</h2>
        <p class="hint">Ученик должен прочитать теорию и выполнить задачу в каждой обязательной теме. Условие по предыдущей теме применяется вместе со связями.</p>
        ${select("relationTopic", "Для какой темы", ordered, selected.id, 'data-pick="relationTopic"')}
        <fieldset class="relation-options">
          <legend>Обязательные темы</legend>
          ${ordered.filter(([id]) => id !== selected.id).map(([id, label]) => `<label class="check-option">
            <input type="checkbox" data-prerequisite="${html(id)}" ${selected.prerequisites.includes(id) ? "checked" : ""}>
            <span>${html(label)}</span>
          </label>`).join("")}
        </fieldset>
      </section>
      <div class="actions">
        <button type="submit">Сохранить порядок и связи</button>
        <button class="secondary" type="button" data-action="openMaterial" data-topic="${html(selected.id)}" data-kind="theory">Открыть материалы темы</button>
      </div>
    </form>`;
}

export function overviewView(data) {
  const open = data.decisions.filter(item => !item.result);
  const checked = data.decisions.filter(item => item.result);
  const showDecisions = items => items.map(item => `<article class="record static-record">
    <strong>${html(item.action)}</strong>
    <span>${html(item.result ? `${item.metric} · ${metricValue(item.metric, item.sample)}` : item.observation)}</span>
    ${item.result ? `<span>${html(episodeCount(item.sample?.total ?? 0))} · ${html(item.from)} — ${html(item.to)}</span>${body(item.result)}` : ""}
  </article>`).join("");
  return `${introduction("Обзор программы", "Основы Python · состояние материалов, открытые проблемы и результаты проверок.")}
    <div class="stats">
      ${stat("Темы", data.topics.length)}
      ${stat("Группы", Object.keys(data.groups).length)}
      ${stat("Открытые решения", open.length)}
      ${stat("Проверено", checked.length)}
    </div>
    <section class="panel stack"><h2>Темы программы</h2>
      ${data.topics.map(topic => `<div class="history-row"><strong>${html(topic.title)}</strong>
        <div class="actions">${["theory", "task"].map(kind => {
          const version = topic.materials[kind].versions.at(-1);
          return chip(`${types[kind]} · ${version ? `v${version.number}` : "готовится"}`);
        }).join("")}</div></div>`).join("")}
    </section>
    <div class="split">
      <section class="panel stack"><h2>Открытые проблемы</h2>${showDecisions(open) || '<p class="hint">Открытых решений нет.</p>'}</section>
      <section class="panel stack"><h2>Проверенный эффект</h2>${showDecisions(checked) || '<p class="hint">Результатов пока нет.</p>'}</section>
    </div>`;
}

export function accessView(data) {
  return `${introduction("Доступ к кабинету", "Выдай или отзови доступ для тестовой учётной записи методиста.")}
    <section class="panel stack"><h2>Учётные записи методистов</h2>
      ${data.accounts.map(account => `<div class="history-row"><div class="actions">
        <strong>${html(account.name)}</strong>${chip(account.allowed ? "Доступ выдан" : "Доступ закрыт", account.allowed ? "green" : "amber")}
        </div><button class="${account.allowed ? "secondary" : ""}" data-action="setAccess" data-id="${html(account.id)}" data-allowed="${!account.allowed}">${account.allowed ? "Отозвать доступ" : "Выдать доступ"}</button>
      </div>`).join("")}
    </section>`;
}

function lessonStatus(topic) {
  if (topic.available) {
    if (topic.progress.includes("task") && topic.progress.includes("theory")) return "Тема пройдена";
    return "Тема открыта";
  }
  const verbs = { full: "полностью пройти", task: "выполнить задачу темы", theory: "прочитать теорию темы" };
  const pending = topic.requirements.filter(item => !item.met);
  return `Нужно ${pending.map(item => `${verbs[item.condition]} «${item.title}»`).join(", ")}.`;
}

export function studentView(data, ui) {
  const selected = data.topics.find(topic => topic.id === ui.lesson && topic.available)
    ?? data.topics.find(topic => topic.available);
  return `${introduction("Учебные темы", "Основы Python · опубликованные материалы и учебная последовательность.")}
    <div class="split analytics-grid">
      <section class="panel stack"><h2>Порядок прохождения</h2>
        <div class="record-list">${data.topics.map((topic, index) => `<button class="record" data-action="openLesson" data-id="${html(topic.id)}" aria-pressed="${selected.id === topic.id}" ${topic.available ? "" : "disabled"}>
          <strong>${index + 1}. ${html(topic.title)}</strong>
          <span>${html(lessonStatus(topic))}</span>
        </button>`).join("")}</div>
      </section>
      <section class="panel stack"><h2>${html(selected.title)}</h2>
        ${["theory", "task"].map(kind => {
          const material = selected.materials[kind];
          return `<article class="lesson-part">
          <div class="panel-heading"><h3>${html(types[kind])}</h3>${material ? chip(`v${material.number}`) : ""}</div>
          ${material ? `${body(material.text)}
          <button class="secondary small" data-action="markProgress" data-topic="${html(selected.id)}" data-kind="${kind}" ${selected.progress.includes(kind) ? "disabled" : ""}>
            ${kind === "theory" ? (selected.progress.includes(kind) ? "Теория прочитана" : "Отметить теорию прочитанной") : (selected.progress.includes(kind) ? "Задача выполнена" : "Отметить задачу выполненной")}
          </button>` : '<p class="hint">Материал готовится к публикации.</p>'}
        </article>`;
        }).join("")}
      </section>
    </div>`;
}
