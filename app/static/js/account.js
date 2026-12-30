import { NETWORK_ERROR, detailFrom, statusMessage } from "./errors.js";
import { reloadTasks, showError } from "./tasks.js";
import { resetWindows } from "./windows.js";

var profileButton = document.getElementById("profile-button");
var accountModal = document.getElementById("account-modal");
var accountTitle = document.getElementById("account-title");
var loginForm = document.getElementById("login-form");
var registerForm = document.getElementById("register-form");
var cabinetView = document.getElementById("cabinet-view");
var cabinetLogin = document.getElementById("cabinet-login");
var accountError = document.getElementById("account-error");
var currentLogin = document.body.dataset.login || "";

function showAccountError(message) {
  if (!message) {
    accountError.hidden = true;
    accountError.textContent = "";
    return;
  }
  accountError.hidden = false;
  accountError.textContent = message;
}

function showAccountState(state) {
  loginForm.hidden = state !== "login";
  registerForm.hidden = state !== "register";
  cabinetView.hidden = state !== "cabinet";
  accountTitle.textContent = state === "register" ? "Регистрация" : state === "cabinet" ? "Личный кабинет" : "Вход";
  showAccountError("");
}

var accountWindow = accountModal.querySelector(".account-window");
var accountDrag = null;

function centerAccountWindow() {
  accountWindow.style.position = "fixed";
  accountWindow.style.margin = "0";
  accountWindow.style.transform = "none";
  var width = accountWindow.offsetWidth;
  var height = accountWindow.offsetHeight;
  var left = Math.max(0, Math.round((window.innerWidth - width) / 2));
  var top = Math.max(0, Math.round((window.innerHeight - height) / 2));
  accountWindow.style.left = left + "px";
  accountWindow.style.top = top + "px";
}

function openAccount() {
  showAccountState(currentLogin ? "cabinet" : "login");
  if (currentLogin) {
    cabinetLogin.textContent = currentLogin;
  }
  accountModal.hidden = false;
  centerAccountWindow();
}

accountTitle.addEventListener("pointerdown", function (event) {
  if (event.button !== 0) {
    return;
  }
  var rect = accountWindow.getBoundingClientRect();
  accountDrag = {
    dx: event.clientX - rect.left,
    dy: event.clientY - rect.top
  };
  accountTitle.setPointerCapture(event.pointerId);
});

accountTitle.addEventListener("pointermove", function (event) {
  if (!accountDrag) {
    return;
  }
  var rect = accountWindow.getBoundingClientRect();
  var maxLeft = Math.max(0, window.innerWidth - Math.min(rect.width, 160));
  var maxTop = Math.max(0, window.innerHeight - 48);
  var left = Math.min(Math.max(0, event.clientX - accountDrag.dx), maxLeft);
  var top = Math.min(Math.max(0, event.clientY - accountDrag.dy), maxTop);
  accountWindow.style.left = left + "px";
  accountWindow.style.top = top + "px";
});

accountTitle.addEventListener("pointerup", function () {
  accountDrag = null;
});
accountTitle.addEventListener("pointercancel", function () {
  accountDrag = null;
});

function closeAccount() {
  accountModal.hidden = true;
}

function authRequest(url, login, password) {
  return fetch(url, {
    method: "POST",
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json"
    },
    body: JSON.stringify({ login: login, password: password })
  }).then(function (response) {
    return response.json().then(function (data) {
      return { ok: response.ok, status: response.status, data: data };
    }, function () {
      return { ok: false, status: response.status, data: {} };
    });
  });
}

function guestTasksLeftMessage(data) {
  var left = data && data.guest_tasks_left;
  if (!left) {
    return "";
  }
  return "Лимит задач: гостевые задачи не перенесены (" + left + " шт.). Они сохранены в этом браузере и будут видны после выхода.";
}

profileButton.addEventListener("dblclick", function (event) {
  event.preventDefault();
  if (!accountModal.hidden) {
    closeAccount();
    return;
  }
  openAccount();
});

accountModal.addEventListener("click", function (event) {
  if (event.target.closest("[data-close]")) {
    closeAccount();
  }
});

document.getElementById("show-register").addEventListener("click", function () {
  showAccountState("register");
  document.getElementById("register-name").focus();
});

loginForm.addEventListener("submit", function (event) {
  event.preventDefault();
  authRequest("/auth/login", document.getElementById("login-name").value, document.getElementById("login-password").value).then(function (result) {
    if (!result.ok) {
      showAccountError(statusMessage(result.status) || (result.data && result.data.detail) || "Неверный логин или пароль.");
      return;
    }
    currentLogin = result.data.login;
    document.body.dataset.login = currentLogin;
    loginForm.reset();
    closeAccount();
    resetWindows();
    reloadTasks().then(function () {
      showError(guestTasksLeftMessage(result.data));
    });
  }).catch(function () {
    showAccountError(NETWORK_ERROR);
  });
});

registerForm.addEventListener("submit", function (event) {
  event.preventDefault();
  authRequest("/auth/register", document.getElementById("register-name").value, document.getElementById("register-password").value).then(function (result) {
    if (!result.ok) {
      showAccountError(statusMessage(result.status) || (result.data && result.data.detail) || "Не удалось зарегистрироваться.");
      return;
    }
    currentLogin = result.data.login;
    document.body.dataset.login = currentLogin;
    registerForm.reset();
    closeAccount();
    resetWindows();
    reloadTasks().then(function () {
      showError(guestTasksLeftMessage(result.data));
    });
  }).catch(function () {
    showAccountError(NETWORK_ERROR);
  });
});

function signOut(url) {
  fetch(url, { method: "POST", headers: { Accept: "application/json" } }).then(function (response) {
    if (!response.ok) {
      return detailFrom(response).then(showAccountError);
    }
    currentLogin = "";
    delete document.body.dataset.login;
    loginForm.reset();
    registerForm.reset();
    showAccountState("login");
    resetWindows();
    reloadTasks();
  }).catch(function () {
    showAccountError(NETWORK_ERROR);
  });
}

document.getElementById("logout-button").addEventListener("click", function () {
  signOut("/auth/logout");
});

document.getElementById("logout-all-button").addEventListener("click", function () {
  signOut("/auth/logout-all");
});
