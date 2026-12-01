const schools = {
  north: {
    name: "Школа № 5",
    group: "7А",
    formula: "2x + 3 = 11",
    wrong: "2x = 11",
    correct: "2x = 8",
    other: "2x = 14",
    answer: "4",
    value: "3",
    sourceName: "Памятка школы № 5",
    source: "Чтобы убрать слагаемое из уравнения, вычти его из обеих частей. Затем раздели обе части на коэффициент при неизвестном."
  },
  east: {
    name: "Школа № 18",
    group: "7Б",
    formula: "3y + 6 = 21",
    wrong: "3y = 21",
    correct: "3y = 15",
    other: "3y = 27",
    answer: "5",
    value: "6",
    sourceName: "Карточка школы № 18",
    source: "Представь равенство как весы. Если с одной чаши убрать шесть единиц, столько же нужно убрать с другой. После этого раздели обе части на число при неизвестном."
  }
};

const storageKey = "education-hub.math.v1";
let selectedSchool;
try {
  selectedSchool = localStorage.getItem(storageKey);
} catch {
  // The demo remains usable when browser storage is unavailable.
}

const picker = document.querySelector("#school");
const page = document.querySelector("#page");
const notice = document.querySelector("#notice");
const navigation = [...document.querySelectorAll("nav a")];
let schoolId = Object.hasOwn(schools, selectedSchool) ? selectedSchool : "north";
let preview = false;
let noticeTimer;
const records = {};

function record() {
  if (!records[schoolId]) {
    try {
      records[schoolId] = JSON.parse(localStorage.getItem(storageKey + "." + schoolId));
    } catch {
      // A school with unavailable storage starts with the default state.
    }
  }
  return records[schoolId] ??= { attempts: 0 };
}

function persist() {
  try {
    localStorage.setItem(storageKey, schoolId);
    localStorage.setItem(storageKey + "." + schoolId, JSON.stringify(record()));
  } catch {
    notify("Браузер не сохранил изменения между посещениями.");
  }
}

function notify(message) {
  clearTimeout(noticeTimer);
  notice.textContent = message;
  noticeTimer = setTimeout(() => { notice.textContent = ""; }, 5000);
}

function escape(value) {
  const node = document.createElement("span");
  node.textContent = value;
  return node.innerHTML;
}

function heading(title, context, description) {
  return `<p class="eyebrow">${context}</p><h1 tabindex="-1">${title}</h1>${description ? `<p class="secondary">${description}</p>` : ""}`;
}

function lessonView(lesson, school) {
  return `<article class="panel" id="lesson-view" tabindex="-1">
    <h2>${escape(lesson.title)}</h2>
    <h3 id="lesson-rule" tabindex="-1">Правило</h3>
    <p class="source">${escape(lesson.theory)}</p>
    <h3>Пример</h3>
    <p>В уравнении z + 2 = 6 вычитаем 2 из обеих частей. Получается z = 4.</p>
    <h3>Задание</h3>
    <p>Решите уравнение <strong>${school.formula}</strong>.</p>
  </article>`;
}

function catalog() {
  return `<section class="hero"><div>
    <p class="eyebrow">Школа</p>
    <h1 tabindex="-1">Школьная математика</h1>
    <p>7-й класс · Линейные уравнения</p>
    </div><div class="formula" aria-hidden="true">ax + b = c</div></section>
    <section class="panel"><h2>Первый урок</h2>
    <p>Как сохранить равенство, когда переносишь слагаемое.</p>
    <div class="actions"><a class="button" href="#methodist">Подготовить урок</a><a class="button outline" href="#student">Открыть как ученик</a></div></section>
    <section class="panel"><h2>Университет</h2><p class="secondary">Вузовские предметы появятся после школьного пилота.</p></section>`;
}

function methodist(school, data) {
  const draft = data.draft;
  return heading("Кабинет методиста", school.name, "Загрузите материал, проверьте черновик и опубликуйте урок.") + `
    <section class="panel"><h2>Учебный материал</h2>
    <label class="field">Загрузить текстовый файл <input id="source-file" type="file" accept=".txt,.md,text/plain,text/markdown" aria-describedby="file-help"></label>
    <p class="secondary" id="file-help">TXT или Markdown, до 64 КБ. Для прогона используйте вымышленные материалы.</p>
    <div class="actions"><button type="button" class="outline" data-action="sample">Взять пример школы</button></div>
    ${data.source ? `<p class="source"><strong>${escape(data.source.name)}</strong><br>${escape(data.source.text)}</p>
    <button type="button" data-action="draft">${draft ? "Пересобрать черновик" : "Сделать урок"}</button>` : ""}
    </section>
    ${draft ? `<section class="panel"><h2>Черновик урока</h2>
    <form id="draft-form">
    <label class="field">Название <input name="title" required maxlength="100"></label>
    <label class="field">Теория <textarea name="theory" required rows="5" maxlength="12000"></textarea></label>
    <div class="actions">
    <button type="submit" class="outline" value="save">Сохранить черновик</button>
    <button type="submit" class="outline" value="preview">Посмотреть глазами ученика</button>
    <button type="submit" value="publish">Опубликовать</button>
    </div></form></section>` : ""}
    ${preview && draft ? lessonView(draft, school) : ""}
    ${data.lesson ? `<section class="panel"><h2>Опубликованный урок</h2>
    <p>${escape(data.lesson.title)}</p><div class="actions">
    <a class="button" href="#teacher">Назначить группе</a>
    ${draft ? "" : '<button class="outline" type="button" data-action="edit">Создать новую редакцию</button>'}
    </div></section>` : ""}`;
}

function teacher(school, data) {
  const assigned = data.assigned;
  return heading("Кабинет преподавателя", school.name, "Назначьте урок и посмотрите, как ученик справился с задачей.") +
    `<section class="panel"><h2>Группа ${school.group}</h2>${data.lesson ?
      `<p>${escape(data.lesson.title)}</p>
      ${assigned ? `<p>Назначен урок «${escape(assigned.title)}».</p><div class="actions">
      <a class="button" href="#student">Открыть как ученик</a>
      ${assigned.revision !== data.lesson.revision ? '<button class="outline" type="button" data-action="assign">Назначить новую редакцию</button>' : ""}
      </div>` : '<button type="button" data-action="assign">Назначить урок</button>'}`
      : '<p>Опубликованных уроков пока нет.</p><a href="#methodist">Перейти в кабинет методиста</a>'}
    </section>${assigned ? `<section class="panel"><h2>Прогресс ученика</h2>
    <p>${data.solved ? "Задача решена" : data.attempts ? "Ученик решает задачу" : "Урок ещё не начат"}</p>
    <p>Отправлено попыток — ${data.attempts}</p></section>` : ""}`;
}

function student(school, data) {
  const title = heading("Мой урок", `${school.name} · ${school.group}`, "");
  if (!data.assigned) {
    return title + '<section class="panel"><p>Преподаватель ещё не назначил урок.</p><a href="#teacher">Перейти к назначению</a></section>';
  }
  const exercise = data.solved ? "<p>Задача решена. Результат виден преподавателю.</p>" :
    `<form id="attempt-form">${data.balanced ?
      `<label class="field">Найдите неизвестное после шага ${school.correct}<input name="answer" type="text" required inputmode="numeric" maxlength="12"></label>` :
      `<fieldset><legend>Что получится, если вычесть ${school.value} из обеих частей?</legend>
      ${[school.wrong, school.correct, school.other].map((step, index) =>
        `<label class="choice"><input type="radio" name="answer" required value="${index}"> ${step}</label>`).join("")}</fieldset>`}
      <button type="submit">Отправить попытку</button></form>`;
  return title + lessonView(data.assigned, school) + `
    <section class="panel"><h2>Решение</h2>${exercise}</section>
    ${data.feedback ? `<section class="panel" id="feedback" tabindex="-1"><h2>Штурман</h2><p>${data.feedback}</p>
    <p class="secondary">${data.assigned.sourceName === school.sourceName && data.assigned.theory === school.source
      ? `Источник — ${escape(school.sourceName)}.` : "Сценарная подсказка к заданию."}
    <button class="outline" type="button" data-action="rule">Открыть правило урока</button></p></section>` : ""}`;
}

const views = { catalog, methodist, teacher, student };

function render({ focus = false, target } = {}) {
  const route = location.hash.slice(1);
  const view = Object.hasOwn(views, route) ? route : "catalog";
  for (const link of navigation) {
    if (link.hash === "#" + view) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  page.innerHTML = views[view](schools[schoolId], record());
  const form = document.querySelector("#draft-form");
  if (form) {
    form.elements.title.value = record().draft.title;
    form.elements.theory.value = record().draft.theory;
  }
  if (target || focus) page.querySelector(target || "h1")?.focus();
}

function update(action) {
  if (action === "rule") {
    document.querySelector("#lesson-rule")?.focus();
    return;
  }
  const data = record();
  const school = schools[schoolId];
  if (action === "sample") data.source = { name: school.sourceName, text: school.source };
  if (action === "draft") {
    if (data.draft && !confirm("Заменить текущий черновик материалом?")) return;
    data.draft = { title: "Линейные уравнения", theory: data.source.text, sourceName: data.source.name };
    preview = false;
  }
  if (action === "edit") data.draft = { ...data.lesson };
  if (action === "assign") {
    if (data.assigned && !confirm("Назначить новую редакцию и сбросить прогресс по этому уроку?")) return;
    data.assigned = { ...data.lesson };
    data.attempts = 0;
    data.balanced = false;
    data.solved = false;
    data.feedback = "";
    notify(`Урок назначен группе ${school.group}.`);
  }
  persist();
  render();
}

page.addEventListener("click", event => {
  const button = event.target.closest("button[data-action]");
  if (button) update(button.dataset.action);
});

page.addEventListener("input", event => {
  if (event.target.form?.id !== "draft-form") return;
  const form = event.target.form;
  record().draft.title = form.elements.title.value;
  record().draft.theory = form.elements.theory.value;
  persist();
});

page.addEventListener("change", async event => {
  if (event.target.id !== "source-file") return;
  const file = event.target.files[0];
  if (!file) return;
  const originalSchool = schoolId;
  try {
    if (!/\.(txt|md)$/i.test(file.name) || file.size > 65536) {
      throw new Error("Подойдёт файл TXT или Markdown до 64 КБ.");
    }
    const source = (await file.text()).trim();
    if (!source || source.length > 12000 || source.includes("\0")) {
      throw new Error("Загрузите текст от 1 до 12 000 символов в UTF-8.");
    }
    if (schoolId !== originalSchool || !event.target.isConnected) return;
    record().source = { name: file.name, text: source };
    persist();
    render();
    notify("Материал загружен.");
  } catch (error) {
    if (event.target.isConnected) {
      event.target.value = "";
      notify(error.message);
    }
  }
});

page.addEventListener("submit", event => {
  event.preventDefault();
  const form = event.target;
  const fields = new FormData(form);
  const data = record();
  const school = schools[schoolId];
  if (form.id === "draft-form") {
    const title = fields.get("title").trim();
    const theory = fields.get("theory").trim();
    if (!title || !theory) return notify("Заполните название и теорию.");
    data.draft = { ...data.draft, title, theory };
    preview = event.submitter?.value === "preview";
    if (event.submitter?.value === "publish") {
      data.lesson = { ...data.draft, revision: (data.lesson?.revision || 0) + 1 };
      delete data.draft;
      notify("Урок опубликован.");
    } else if (!preview) {
      notify("Черновик сохранён.");
    }
    persist();
    render({ target: preview ? "#lesson-view" : undefined });
  } else if (form.id === "attempt-form") {
    const answer = fields.get("answer").trim();
    data.attempts += 1;
    if (data.balanced) {
      data.solved = new RegExp("^\\+?0*" + school.answer + "(?:[.,]0+)?$").test(answer);
      data.feedback = data.solved ? "" : "Подели обе части полученного уравнения на коэффициент при неизвестном.";
    } else {
      data.balanced = answer === "1";
      data.feedback = {
        "0": `Ты вычел ${school.value} только слева. Выполни то же действие справа, чтобы сохранить равенство.`,
        "1": "Равенство сохранилось. Теперь найди неизвестное.",
        "2": `Справа число увеличилось. Проверь знак операции: из обеих частей нужно вычесть ${school.value}.`
      }[answer];
    }
    persist();
    render({ target: data.feedback ? "#feedback" : "h1" });
  }
});

for (const [id, school] of Object.entries(schools)) {
  picker.add(new Option(school.name, id));
}
picker.value = schoolId;
picker.addEventListener("change", () => {
  schoolId = picker.value;
  preview = false;
  try {
    localStorage.setItem(storageKey, schoolId);
  } catch {
    // The selection still applies to this tab.
  }
  render();
});
window.addEventListener("storage", event => {
  for (const id of Object.keys(schools)) {
    if (event.key === storageKey + "." + id || event.key === null) {
      delete records[id];
      if (id === schoolId) render();
    }
  }
});
window.addEventListener("hashchange", () => {
  preview = false;
  render({ focus: true });
});
render();
