const historyList = document.querySelector("#history");
const scrollArea = document.querySelector("#scroll-area");
const messages = document.querySelector("#messages");
const welcome = document.querySelector("#welcome");
const statusLine = document.querySelector("#status");
const title = document.querySelector("#current-title");
const form = document.querySelector("#composer");
const input = document.querySelector("#question");
const send = document.querySelector("#send");
const newChat = document.querySelector("#new-chat");
const menu = document.querySelector("#toggle-history");
const sidebar = document.querySelector("#sidebar");

let current = null;
let busy = false;

async function request(path, body) {
  const options = body === undefined ? {} : {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(body),
  };
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}

function status(message, error = false) {
  statusLine.hidden = !message;
  statusLine.textContent = message;
  statusLine.classList.toggle("error", error);
}

function setBusy(next) {
  busy = next;
  send.disabled = next;
  newChat.disabled = next;
  historyList.querySelectorAll("button").forEach(button => { button.disabled = next; });
}

function node(tag, className, value) {
  const element = document.createElement(tag);
  element.className = className;
  if (value) element.textContent = value;
  return element;
}

function renderMessage(message, active = false) {
  const user = message.role === "user";
  const article = node("article", user ? "message user" : "message assistant");
  article.append(node("div", "message-label", user ? "You" : "Polimi Assistant"));
  article.append(node("p", "message-text", message.text));
  if (message.missing) article.append(node("p", "message-gap", message.missing));
  if (active && message.options?.length) {
    const choices = node("div", "choices");
    for (const option of message.options) {
      const button = node("button", "choice", option);
      button.type = "button";
      button.addEventListener("click", () => sendMessage(option));
      choices.append(button);
    }
    article.append(choices);
  }
  if (message.action) article.append(node("p", "message-action", message.action));
  if (message.sources?.length) {
    const sources = node("div", "sources");
    for (const source of message.sources) {
      const link = node("a", "", source.pdf.replace("Course of Study Regulations", "Regulations") + " · p. " + source.page);
      link.href = "/sources/" + encodeURIComponent(source.pdf) + "#page=" + Number(source.page);
      link.target = "_blank";
      link.rel = "noopener";
      link.title = source.section;
      sources.append(link);
    }
    article.append(sources);
  }
  messages.append(article);
}

function scrollToEnd() {
  scrollArea.scrollTop = scrollArea.scrollHeight;
}

function renderChat(chat) {
  current = chat;
  if (chat) localStorage.setItem("polimi.activeChat", chat.id);
  else localStorage.removeItem("polimi.activeChat");
  title.textContent = chat?.title === "New chat" || !chat ? "Study Plan Assistant" : chat.title;
  messages.replaceChildren();
  welcome.hidden = Boolean(chat?.messages.length);
  const turns = chat?.messages ?? [];
  turns.forEach((message, index) => renderMessage(message, index === turns.length - 1));
  scrollToEnd();
}

async function renderHistory() {
  const chats = await request("/api/chats");
  historyList.replaceChildren();
  for (const chat of chats) {
    const button = node("button", "history-item", chat.title);
    button.type = "button";
    button.title = chat.title;
    button.disabled = busy;
    if (chat.id === current?.id) button.setAttribute("aria-current", "true");
    button.addEventListener("click", () => openChat(chat.id));
    historyList.append(button);
  }
  return chats;
}

function closeSidebar() {
  sidebar.classList.remove("visible");
  menu.setAttribute("aria-expanded", "false");
}

async function openChat(id) {
  if (busy) return;
  setBusy(true);
  try {
    const chat = id ? await request("/api/chats/" + id) : await request("/api/chats", {});
    renderChat(chat);
    status("");
    await renderHistory();
    closeSidebar();
    input.focus();
  } catch (error) {
    status(error.message, true);
  } finally {
    setBusy(false);
  }
}

async function sendMessage(text) {
  if (busy || !text.trim()) return;
  setBusy(true);
  status("Searching the regulations…");
  let saved = false;
  try {
    if (!current) current = await request("/api/chats", {});
    welcome.hidden = true;
    renderMessage({role: "user", text});
    input.value = "";
    scrollToEnd();
    const chat = await request("/api/chats/" + current.id + "/messages", {text});
    saved = true;
    renderChat(chat);
    status("");
    await renderHistory();
  } catch (error) {
    renderChat(current);
    status(error.message, true);
    if (!saved && !input.value) input.value = text;
  } finally {
    setBusy(false);
    input.focus();
  }
}

form.addEventListener("submit", event => {
  event.preventDefault();
  sendMessage(input.value.trim());
});
input.addEventListener("keydown", event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    form.requestSubmit();
  }
});
newChat.addEventListener("click", () => openChat(null));
menu.addEventListener("click", () => {
  const open = sidebar.classList.toggle("visible");
  menu.setAttribute("aria-expanded", String(open));
});
document.querySelectorAll("[data-question]").forEach(button => {
  button.addEventListener("click", () => sendMessage(button.dataset.question));
});

async function restore() {
  setBusy(true);
  try {
    const chats = await renderHistory();
    const last = localStorage.getItem("polimi.activeChat");
    if (chats.some(chat => chat.id === last)) {
      renderChat(await request("/api/chats/" + last));
      await renderHistory();
    }
  } catch (error) {
    status(error.message, true);
  } finally {
    setBusy(false);
  }
}

restore();
