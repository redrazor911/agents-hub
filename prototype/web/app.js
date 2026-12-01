import {
  accessView, analyticsView, decisionsView, loginView, materialsView, overviewView,
  sequenceView, shell, studentView, topicById,
} from "./views.js";
import { lessonView } from "./lesson-view.js";
import { taskBankView } from "./task-bank-view.js";

const app = document.getElementById("app");
const notice = document.getElementById("notice");
const startPages = { methodist: "materials", leader: "overview", student: "lessons" };
const views = {
  materials: materialsView, analytics: analyticsView, decisions: decisionsView,
  sequence: sequenceView, overview: overviewView, access: accessView, lessons: studentView,
  lesson: lessonView,
  tasks: taskBankView,
};
const messages = {
  saveDraft: "Черновик сохранён.",
  publishDraft: "В учебном режиме доступна новая редакция.",
  restoreVersion: "Историческая редакция скопирована в черновик.",
  addEpisode: "Тестовый эпизод добавлен.",
  addDecision: "Методическое решение записано.",
  recordEffect: "Результат проверки сохранён.",
  saveSequence: "Порядок и связи тем сохранены.",
  createTopic: "Тема создана.",
  setAccess: "Доступ обновлён.",
  markProgress: "Прохождение обновлено.",
  approveLesson: "Черновик одобрен. ZIP готов к скачиванию.",
  saveBankTask: "Черновик задачи добавлен в банк темы.",
};

let account;
let data;
let ui;
let busy = false;
let noticeTimer;

function emptyFilters() {
  return { topic: "", group: "", material: "", version: "", from: "", to: "" };
}

function reset() {
  ui = {
    page: startPages[account?.role], topic: "loops", kind: "theory", filters: emptyFilters(),
    episode: null, episodeForm: false, decision: null, newDecision: null, order: null, lesson: null,
    relationTopic: "lists", topicForm: false, lessonFile: null,
    taskCandidate: null, bankTask: null, taskCategory: "main",
  };
}

async function api(path, payload) {
  const post = payload !== undefined;
  const response = await fetch(path, post ? {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
  } : {});
  if (!response.ok) {
    const body = await response.json();
    const error = new Error(body.error || "Запрос не выполнен.");
    error.status = response.status;
    throw error;
  }
  return response.json();
}

function notify(message, tone = "success") {
  clearTimeout(noticeTimer);
  notice.textContent = message;
  notice.dataset.tone = tone;
  noticeTimer = setTimeout(() => { notice.textContent = ""; }, 6000);
}

function render() {
  if (!data || !account?.allowed) {
    app.innerHTML = loginView(account);
    return;
  }
  if (ui.page === "sequence" && !ui.order) {
    ui.order = data.topics.map(({ id, condition, prerequisites }) => ({
      id, condition, prerequisites: [...prerequisites],
    }));
  }
  app.innerHTML = shell(account, ui.page, views[ui.page](data, ui, account));
}

function navigate(page) {
  ui.page = page;
  render();
  document.getElementById("content").focus();
  window.scrollTo({ top: 0 });
}

async function refresh() {
  const current = await api("/api/session");
  const changed = account?.id !== current?.id;
  account = current;
  if (changed || ui.page === undefined) reset();
  data = account?.allowed ? await api("/api/state") : null;
  ui.order = null;
  render();
}

async function selectAccount(id) {
  account = await api("/api/session", { account: id });
  reset();
  await refresh();
}

async function interact(operation) {
  if (busy) return;
  busy = true;
  try {
    await operation();
  } catch (error) {
    if (error.status === 401 || error.status === 403) {
      const current = await api("/api/session").catch(() => account);
      if (current?.id !== account?.id) {
        account = current;
        data = null;
        reset();
        render();
        await refresh().catch(() => {});
      } else if (!current?.allowed) {
        account = current;
        data = null;
        render();
      }
    }
    notify(error.status ? error.message : "Локальный сервер недоступен. Повтори попытку.", "error");
  } finally {
    busy = false;
  }
}

async function change(action, values) {
  const previousTopics = data.topics;
  const bankCandidate = action === "saveBankTask"
    ? data.task_imports[values.topic]?.tasks.find(task => task.key === values.candidate)
    : null;
  data = await api("/api/change", { ...values, action });
  if (action === "addEpisode") {
    const episode = data.episodes.at(-1);
    ui.filters = { ...emptyFilters(), topic: episode.topic, group: episode.group };
    ui.episode = episode.id;
    ui.episodeForm = false;
  } else if (action === "addDecision") {
    ui.decision = data.decisions.at(-1).id;
    ui.newDecision = null;
  } else if (action === "saveSequence") {
    ui.order = null;
  } else if (action === "createTopic") {
    const topic = data.topics.find(item => !previousTopics.some(previous => previous.id === item.id));
    ui.order = null;
    ui.topicForm = false;
    ui.topic = ui.relationTopic = topic.id;
    ui.kind = "theory";
  } else if (action === "saveBankTask") {
    ui.bankTask = bankCandidate.id;
    ui.taskCandidate = null;
    ui.taskCategory = values.category;
  }
  render();
  notify(messages[action]);
}

function materialFields() {
  const topic = topicById(data, ui.topic);
  return { topic: topic.id, material: ui.kind, revision: topic.materials[ui.kind].revision };
}

function updateEditor(field) {
  const topic = topicById(data, ui.topic);
  const material = topic.materials[ui.kind];
  const saved = material.draft?.text ?? material.versions.at(-1)?.text ?? "";
  const changed = saved.replace(/\r\n?/g, "\n") !== field.value;
  app.querySelector('[data-action="publishDraft"]').disabled = changed || !material.draft?.text.trim();
  app.querySelector("#editor-hint").textContent = changed
    ? "Сохрани изменения, чтобы обновить предпросмотр."
    : material.draft ? "Публикация создаст новую редакцию из сохранённого черновика."
    : "Сохрани черновик для предпросмотра и публикации.";
}

async function handleButton(button) {
  const { action, id, topic, kind, version, allowed, index, step, page } = button.dataset;
  if (button.dataset.account) return selectAccount(button.dataset.account);
  if (page) return navigate(page);

  switch (action) {
    case "openBankTask":
      ui.bankTask = id;
      return render();
    case "openImportedTask":
      ui.bankTask = null;
      return render();
    case "buildLesson":
      return sendLessonMessage("Собери первый черновик урока по методичке.", button.form, button);
    case "approveLesson": {
      const fields = lessonFields();
      return change(action, { ...fields, digest: data.lesson_assistants[fields.topic].draft.digest });
    }
    case "logout":
      await api("/api/logout", {});
      account = null;
      data = null;
      reset();
      return render();
    case "refresh":
      return refresh();
    case "publishDraft":
      return change(action, materialFields());
    case "restoreVersion": {
      const field = app.querySelector("#material-text");
      const material = topicById(data, ui.topic).materials[ui.kind];
      const original = material.draft?.text ?? material.versions.at(-1)?.text ?? "";
      const willReplace = material.draft || original.replace(/\r\n?/g, "\n") !== field.value;
      if (willReplace && !window.confirm("Заменить текст черновика выбранной редакцией?")) return;
      return change(action, { ...materialFields(), version: Number(version) });
    }
    case "toggleEpisodeForm":
      ui.episodeForm = !ui.episodeForm;
      return render();
    case "showEvidence":
      ui.episode = Number(id);
      ui.filters = emptyFilters();
      return navigate("analytics");
    case "openEpisode":
      ui.episode = Number(id);
      return render();
    case "openSlice":
      ui.filters = { ...ui.filters, topic, group: id };
      ui.episode = null;
      render();
      app.querySelector("#episode-list").scrollIntoView({ block: "start" });
      return app.querySelector("#episode-list").focus({ preventScroll: true });
    case "startDecision":
      ui.newDecision = Number(id);
      return navigate("decisions");
    case "cancelDecision":
      ui.newDecision = null;
      return render();
    case "openDecision":
      ui.newDecision = null;
      ui.decision = Number(id);
      return render();
    case "openMaterial":
      ui.topic = topic;
      ui.kind = kind;
      return navigate("materials");
    case "toggleTopicForm":
      ui.topicForm = !ui.topicForm;
      render();
      return app.querySelector(ui.topicForm ? '#topic-title' : '[data-action="toggleTopicForm"]').focus();
    case "moveTopic": {
      const source = Number(index);
      const destination = source + Number(step);
      [ui.order[destination], ui.order[source]] = [ui.order[source], ui.order[destination]];
      return render();
    }
    case "setAccess":
      return change(action, { account: id, allowed: allowed === "true" });
    case "openLesson":
      ui.lesson = id;
      return render();
    case "markProgress":
      ui.lesson = topic;
      return change(action, { topic, material: kind });
  }
}

function lessonFields() {
  const topic = topicById(data, ui.topic).id;
  return { topic, revision: data.lesson_assistants[topic]?.revision ?? 0 };
}

async function sendLessonMessage(message, form, trigger) {
  const field = form.elements.message;
  const fieldWasActive = document.activeElement === field || document.activeElement === trigger;
  const label = trigger.textContent;
  const buttons = [...form.querySelectorAll("button")];
  for (const button of buttons) button.disabled = true;
  field.disabled = true;
  trigger.textContent = "Готовлю ответ…";
  try {
    data = await api("/api/change", { ...lessonFields(), action: "lessonTalk", message });
    render();
    app.querySelector(".lesson-messages")?.lastElementChild?.scrollIntoView({ block: "nearest" });
    if (fieldWasActive) app.querySelector('[data-form="lessonTalk"] textarea')?.focus({ preventScroll: true });
  } finally {
    if (form.isConnected) {
      field.disabled = false;
      for (const button of buttons) button.disabled = false;
      trigger.textContent = label;
    }
  }
}

function fileBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.addEventListener("load", () => resolve(reader.result.split(",")[1]));
    reader.addEventListener("error", reject);
    reader.readAsDataURL(file);
  });
}

async function uploadLessonSource(file) {
  if (!file?.size || file.size > 2 * 1024 * 1024) {
    notify("Выбери непустой файл размером до 2 МБ.", "error");
    return;
  }
  const fields = lessonFields();
  const current = data.lesson_assistants[fields.topic];
  if (current?.messages.length && !window.confirm("Заменить методичку и начать новый диалог по теме?")) return;
  const packed = await fileBase64(file);
  data = await api("/api/lesson/source", { ...fields, filename: file.name, file: packed });
  ui.lessonFile = null;
  render();
  notify("Методичка загружена.");
}

async function uploadTaskArchive(file) {
  if (!file?.size || file.size > 4 * 1024 * 1024) {
    notify("Выбери непустой ZIP размером до 4 МБ.", "error");
    return;
  }
  const topic = topicById(data, ui.topic).id;
  const packed = await fileBase64(file);
  data = await api("/api/tasks/import", { topic, filename: file.name, file: packed });
  ui.bankTask = null;
  ui.taskCandidate = null;
  render();
  notify("ZIP проверен. Выбери задачу для просмотра.");
}

async function submit(form) {
  const fields = new FormData(form);
  const values = Object.fromEntries(fields);
  const action = form.dataset.form;
  if (action === "taskArchive") return uploadTaskArchive(fields.get("archive"));
  if (action === "saveBankTask") {
    return change(action, { ...values, topic: topicById(data, ui.topic).id });
  }
  if (action === "lessonSource") return uploadLessonSource(fields.get("source"));
  if (action === "lessonTalk") return sendLessonMessage(values.message, form, form.querySelector('button[type="submit"]'));
  if (action === "saveDraft") {
    return change(action, { ...materialFields(), text: values.text });
  }
  if (action === "addEpisode") {
    const [topic, material, version] = values.target.split("|");
    return change(action, {
      ...values, topic, material, version: Number(version), attempts: Number(values.attempts),
      hints: Number(values.hints), solved: values.solved === "yes",
    });
  }
  if (action === "addDecision") {
    const [kind, version] = values.target.split("|");
    return change(action, { ...values, kind, version: Number(version), episode: ui.newDecision });
  }
  if (action === "recordEffect") {
    return change(action, { ...values, id: ui.decision, version: Number(values.version) });
  }
  if (action === "saveSequence") {
    return change(action, { topics: ui.order, revision: data.sequence_revision });
  }
  if (action === "createTopic") {
    return change(action, {
      title: values.title, position: Number(values.position), prerequisites: fields.getAll("prerequisites"),
      topics: ui.order, revision: data.sequence_revision,
    });
  }
}

async function loadFile(input) {
  const file = input.files[0];
  if (!file) return;
  if (file.size > 64000) {
    notify("Текстовый файл слишком большой.", "error");
    input.value = "";
    return;
  }
  let text;
  try {
    text = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
  } catch {
    notify("Не удалось прочитать файл. Загрузи текст в кодировке UTF-8.", "error");
    input.value = "";
    return;
  }
  if (!input.isConnected) return;
  if (text.length > 16000 || text.includes("\u0000")) {
    notify("Нужен текстовый файл UTF-8 до 16 000 символов.", "error");
    input.value = "";
    return;
  }
  const field = app.querySelector("#material-text");
  field.value = text;
  updateEditor(field);
  notify("Текст загружен в редактор.");
}

app.addEventListener("click", event => {
  const button = event.target.closest("button[data-account], button[data-page], button[data-action]");
  if (button) interact(() => handleButton(button));
});

app.addEventListener("submit", event => {
  const form = event.target.closest("form[data-form]");
  if (!form) return;
  event.preventDefault();
  interact(() => submit(form));
});

app.addEventListener("input", event => {
  if (event.target.id === "material-text") updateEditor(event.target);
});

app.addEventListener("change", event => {
  const field = event.target;
  const { pick, filter, condition, prerequisite, upload } = field.dataset;
  if (pick) {
    ui[pick] = field.value;
    if (pick === "taskCandidate" || pick === "topic") ui.bankTask = null;
    render();
    app.querySelector(`[data-pick="${pick}"]`).focus();
  } else if (filter || (field.type === "date" && field.closest(".filters"))) {
    const key = filter || field.name;
    ui.filters[key] = field.value;
    render();
    app.querySelector(`.filters [name="${field.name}"]`).focus();
  } else if (condition) {
    ui.order.find(item => item.id === condition).condition = field.value;
  } else if (prerequisite) {
    const topic = ui.order.find(item => item.id === ui.relationTopic);
    topic.prerequisites = field.checked
      ? [...topic.prerequisites, prerequisite]
      : topic.prerequisites.filter(key => key !== prerequisite);
  } else if (upload !== undefined) {
    interact(() => loadFile(field));
  }
});

reset();
render();
interact(refresh);
