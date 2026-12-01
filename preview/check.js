const state = document.getElementById("state");

async function checkBackend() {
  try {
    const response = await fetch("/_dev/backend-status", {
      cache: "no-store",
      redirect: "error",
    });
    if (response.ok && (await response.text()).trim() === "ok") {
      state.textContent = "Предпросмотр связан со стендом Fornex.";
      return;
    }
  } catch {
    // Страница также запускается локально без подключения к стенду.
  }
  state.textContent = "Связь со стендом недоступна. Страница загружена.";
}

checkBackend();
