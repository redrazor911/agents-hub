const page = document.querySelector("#page");
const account = document.querySelector("#account");
const navigation = document.querySelector("#navigation");
const notice = document.querySelector("#notice");
const labels = { methodist: "Методист", teacher: "Преподаватель", student: "Ученик" };
let state = null;
let preview = false;
let busy = false;
let noticeTimer;

async function request(action, body) {
  const response = await fetch("/api/" + action, body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body)
  });
  const result = await response.json();
  if (!response.ok) {
    const error = new Error(result.error);
    error.status = response.status;
    throw error;
  }
  return result;
}

function notify(message) {
  clearTimeout(noticeTimer);
  notice.textContent = message;
  noticeTimer = setTimeout(() => { notice.textContent = ""; }, 6000);
}

function text(value) {
  const node = document.createElement("span");
  node.textContent = value;
  return node.innerHTML;
}

function heading(title, description = "") {
  const context = state ? `<p class="eyebrow">${text(state.school.name)} · Школьная математика</p>` : "";
  return context + `<h1 tabindex="-1">${title}</h1>${description ? `<p class="secondary">${description}</p>` : ""}`;
}

function lessonView(lesson) {
  return `<article class="panel" id="lesson-view" tabindex="-1">
    <h2>${text(lesson.title)}</h2>
    <h3 id="lesson-rule" tabindex="-1">Правило</h3>
    <p class="source">${text(lesson.theory)}</p>
    <h3>Пример</h3><p>В уравнении z + 2 = 6 вычитаем 2 из обеих частей. Получается z = 4.</p>
    <h3>Задание</h3><p>Решите уравнение <strong>${text(state.school.formula)}</strong>.</p>
  </article>`;
}

function loginView() {
  return heading("Вход в учебный хаб", "Войдите под одной из шести локальных тестовых учётных записей.") +
    `<section class="panel"><form id="login">
      <label class="field">Логин <input name="username" required list="test-users" autocomplete="username"></label>
      <datalist id="test-users">
        <option value="north-methodist">Школа № 5 · Методист</option>
        <option value="north-teacher">Школа № 5 · Преподаватель</option>
        <option value="north-student">Школа № 5 · Ученик</option>
        <option value="east-methodist">Школа № 18 · Методист</option>
        <option value="east-teacher">Школа № 18 · Преподаватель</option>
        <option value="east-student">Школа № 18 · Ученик</option>
      </datalist>
      <label class="field">Пароль <input name="password" type="password" required autocomplete="current-password"></label>
      <button type="submit">Войти</button>
    </form>
    <p class="secondary">Пароли создаются при запуске сервера в локальном файле accounts.json.</p></section>`;
}

function methodist() {
  const { source, draft, lesson } = state;
  return heading("Кабинет методиста", "Загрузите материал, проверьте черновик и опубликуйте урок.") +
    `<section class="panel"><h2>Учебный материал</h2>
    <label class="field">Загрузить текстовый файл <input id="source-file" type="file" accept=".txt,.md" aria-describedby="file-help"></label>
    <p class="secondary" id="file-help">TXT или Markdown в UTF-8, до 64 КБ и 12 000 символов.</p>
    <div class="actions"><button class="outline" type="button" data-action="sample">Взять пример школы</button></div>
    ${source ? `<p class="source"><strong>${text(source.name)}</strong><br>${text(source.contents)}</p>
    <button type="button" data-action="draft">${draft ? "Пересобрать черновик" : "Сделать урок"}</button>` : ""}
    </section>
    ${draft ? `<section class="panel"><h2>Черновик урока</h2><form id="draft">
      <label class="field">Название <input name="title" required maxlength="100"></label>
      <label class="field">Теория <textarea name="theory" required rows="5" maxlength="12000"></textarea></label>
      <div class="actions">
        <button type="submit" class="outline" value="save">Сохранить черновик</button>
        <button type="submit" class="outline" value="preview">Посмотреть глазами ученика</button>
        <button type="submit" value="publish">Опубликовать</button>
      </div>
    </form></section>` : ""}
    ${preview && draft ? lessonView(draft) : ""}
    ${lesson ? `<section class="panel"><h2>Опубликованный урок</h2>
    <p>${text(lesson.title)} · редакция ${lesson.revision}</p>
    ${draft ? "" : '<button class="outline" type="button" data-action="edit">Создать новую редакцию</button>'}
    </section>` : ""}`;
}

function teacher() {
  const { lesson, assigned, school, solved, attempts } = state;
  const assignmentButton = '<button type="button" data-action="assign">' +
    (assigned ? "Назначить новую редакцию" : "Назначить урок") + "</button>";
  return heading("Кабинет преподавателя", "Назначьте урок и посмотрите результат группы.") +
    `<section class="panel"><h2>Группа ${text(school.group)}</h2>
      ${lesson ? `<p>${text(lesson.title)} · редакция ${lesson.revision}</p>` : "<p>Опубликованных уроков пока нет.</p>"}
      ${assigned ? `<p>Назначен урок «${text(assigned.title)}», редакция ${assigned.revision}.</p>` : ""}
      ${lesson && assigned?.lessonId !== lesson.id ? assignmentButton : ""}
    </section>
    ${assigned ? `<section class="panel"><h2>Прогресс ученика</h2>
      <p>${solved ? "Задача решена" : attempts ? "Ученик решает задачу" : "Урок ещё не начат"}</p>
      <p>Отправлено попыток — ${attempts}</p>
    </section>` : ""}`;
}

function student() {
  const { school, assigned, balanced, solved, feedback, feedbackSource } = state;
  const title = heading("Мой урок", `Группа ${text(school.group)}`);
  if (!assigned) return title + '<section class="panel"><p>Преподаватель ещё не назначил урок.</p></section>';
  const exercise = solved ? "<p>Задача решена. Результат виден преподавателю.</p>" :
    `<form id="attempt">${balanced ?
      `<label class="field">Найдите неизвестное после шага ${text(school.choices[1])}<input name="answer" required inputmode="numeric" maxlength="12"></label>` :
      `<fieldset><legend>Что получится, если вычесть ${school.value} из обеих частей?</legend>
      ${school.choices.map((step, index) =>
        `<label class="choice"><input type="radio" name="answer" required value="${index}"> ${text(step)}</label>`).join("")}
      </fieldset>`}
      <button type="submit">Отправить попытку</button></form>`;
  return title + lessonView(assigned) + `<section class="panel"><h2>Решение</h2>${exercise}</section>
    ${feedback ? `<section class="panel" id="feedback" tabindex="-1"><h2>Штурман</h2>
      <p>${text(feedback)}</p><p class="secondary">${feedbackSource ? `Источник — ${text(feedbackSource)}.` : "Сценарная подсказка к заданию."}</p>
      <button class="outline" type="button" data-action="rule">Открыть правило урока</button>
    </section>` : ""}`;
}

const views = { methodist, teacher, student };

function draftEdits() {
  const form = page.querySelector("#draft");
  return form && Object.fromEntries(new FormData(form));
}

function render(target, edits) {
  account.innerHTML = state ?
    `<span>${text(state.school.name)} · ${labels[state.role]}</span><button class="outline" type="button" data-action="logout">Выйти</button>` : "";
  navigation.innerHTML = state ?
    `<a href="/" aria-current="page">${labels[state.role]}</a>` : '<a href="/" aria-current="page">Вход</a>';
  page.innerHTML = state ? views[state.role]() : loginView();
  const draftForm = page.querySelector("#draft");
  if (draftForm) {
    draftForm.elements.title.value = (edits || state.draft).title;
    draftForm.elements.theory.value = (edits || state.draft).theory;
  }
  if (target) page.querySelector(target)?.focus();
}

async function run(operation) {
  if (busy) return;
  busy = true;
  try {
    await operation();
  } catch (error) {
    if (error.status === 401 && state) {
      state = null;
      preview = false;
      render("h1");
    }
    notify(error.message);
  } finally {
    busy = false;
  }
}

async function mutate(action, data = {}) {
  state = await request(action, { ...data, actor: state.username });
}

async function updateSource(data) {
  const updated = await request("source", { ...data, actor: state.username });
  state.source = updated.source;
  const conflict = updated.draft?.id !== state.draft?.id;
  notify(conflict
    ? "Материал загружен. Черновик изменился в другой вкладке. Скопируйте свои правки перед обновлением страницы."
    : "Материал загружен.");
}

async function click(action) {
  let edits;
  if (action === "rule") {
    page.querySelector("#lesson-rule")?.focus();
    return;
  }
  if (action === "logout") {
    await request("logout", {});
    state = null;
    preview = false;
  } else if (action === "sample") {
    edits = draftEdits();
    await updateSource({ sample: true });
  } else if (action === "draft" || action === "edit") {
    if (state.draft && !confirm("Заменить текущий черновик материалом?")) return;
    await mutate("draft", {
      draftId: state.draft?.id ?? null,
      fromLesson: action === "edit",
      lessonId: state.lesson?.id,
      sourceId: state.source?.id
    });
    preview = false;
  } else if (action === "assign") {
    await mutate("assign", { lessonId: state.lesson.id });
    notify("Урок назначен группе.");
  }
  render(action === "logout" ? "h1" : undefined, edits);
}

document.addEventListener("click", event => {
  const button = event.target.closest("[data-action]");
  if (button) run(() => click(button.dataset.action));
});

page.addEventListener("change", event => {
  if (event.target.id !== "source-file" || !event.target.files.length) return;
  const [file] = event.target.files;
  event.target.value = "";
  run(async () => {
    if (!/\.(txt|md)$/i.test(file.name) || file.size > 65536) {
      throw new Error("Подойдёт файл TXT или Markdown до 64 КБ.");
    }
    let contents;
    try {
      contents = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
    } catch {
      throw new Error("Сохраните файл в UTF-8 и загрузите снова.");
    }
    const edits = draftEdits();
    await updateSource({ name: file.name, contents });
    render(undefined, edits);
  });
});

page.addEventListener("submit", event => {
  event.preventDefault();
  const form = event.target;
  const fields = Object.fromEntries(new FormData(form));
  run(async () => {
    if (form.id === "login") {
      await request("login", fields);
      state = await request("state");
      render("h1");
    } else if (form.id === "draft") {
      const action = event.submitter?.value || "save";
      await mutate(action === "publish" ? "publish" : "save", { ...fields, draftId: state.draft.id });
      preview = action === "preview";
      render(preview ? "#lesson-view" : undefined);
      if (!preview) notify(action === "publish" ? "Урок опубликован." : "Черновик сохранён.");
    } else if (form.id === "attempt") {
      await mutate("attempt", { ...fields, attempts: state.attempts, assignmentId: state.assigned.id });
      render(state.feedback ? "#feedback" : "h1");
    }
  });
});

run(async () => {
  try {
    state = await request("state");
  } catch (error) {
    if (error.status !== 401) {
      page.innerHTML = heading("Хаб недоступен", "Проверьте, что сервер запущен, и обновите страницу.");
      throw error;
    }
  }
  render();
});
