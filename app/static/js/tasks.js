import { NETWORK_ERROR, detailFrom, statusMessage } from "./errors.js";

export var addForm = document.getElementById("add-form");
var titleInput = document.getElementById("title");
export var list = document.getElementById("task-list");
var empty = document.getElementById("empty");
var errorBox = document.getElementById("error");
export var status = document.getElementById("status-count");
var tip = document.getElementById("field-tip");
var tipTitle = document.getElementById("field-tip-title");
var tipText = document.getElementById("field-tip-text");
var tipMode = null;
var caret = document.getElementById("pixel-caret");
var caretMeasure = document.createElement("canvas").getContext("2d");

addForm.noValidate = true;

function placeCaret() {
  if (document.activeElement !== titleInput) {
    caret.hidden = true;
    return;
  }
  var style = getComputedStyle(titleInput);
  caretMeasure.font = style.font;
  var textWidth = caretMeasure.measureText(titleInput.value.slice(0, titleInput.selectionStart || 0)).width;
  var caretHeight = 18;
  caret.hidden = false;
  caret.style.left = (parseFloat(style.paddingLeft) + textWidth - titleInput.scrollLeft) + "px";
  caret.style.top = ((titleInput.clientHeight - caretHeight) / 2) + "px";
}

function showTip(mode, title, text) {
  tipMode = mode;
  tipTitle.textContent = title;
  tipText.textContent = text;
  tip.hidden = false;
}

function hideTip(mode) {
  if (mode && tipMode !== mode) {
    return;
  }
  tip.hidden = true;
  tipMode = null;
}

function showError(message) {
  if (!message) {
    errorBox.hidden = true;
    errorBox.textContent = "";
    return;
  }
  errorBox.hidden = false;
  errorBox.textContent = message;
}

function updateCount() {
  var count = list.querySelectorAll(".task-row").length;
  status.textContent = "Задач: " + count;
  empty.hidden = count !== 0;
  list.hidden = count === 0;
}

export function reloadTasks() {
  return fetch("/tasks", { headers: { Accept: "application/json" } }).then(function (response) {
    if (!response.ok) {
      showError(statusMessage(response.status) || "Не удалось загрузить задачи.");
      return null;
    }
    return response.json().then(function (tasks) {
      list.replaceChildren();
      tasks.forEach(function (task) {
        list.appendChild(taskRow(task));
      });
      updateCount();
    });
  }).catch(function () {
    showError(NETWORK_ERROR);
  });
}

function toggleTask(form) {
  var item = form.closest(".task-item");
  var checkbox = form.querySelector('input[type="checkbox"]');
  var previous = item.classList.contains("done");
  return fetch(form.action, {
    method: "POST",
    headers: { Accept: "application/json" }
  }).then(function (response) {
    if (!response.ok) {
      checkbox.checked = previous;
      return detailFrom(response).then(showError);
    }
    return response.json().then(function (task) {
      showError("");
      checkbox.checked = task.done;
      item.classList.toggle("done", task.done);
    });
  }).catch(function () {
    checkbox.checked = previous;
    showError(NETWORK_ERROR);
  });
}

var rowTemplate = document.getElementById("task-row-template");

function taskRow(task) {
  var item = rowTemplate.content.firstElementChild.cloneNode(true);
  var base = "/tasks/" + encodeURIComponent(task.id);
  item.dataset.id = task.id;
  item.classList.toggle("done", Boolean(task.done));
  item.querySelector(".edit-slot").action = base + "/edit";
  item.querySelector(".edit-title").value = task.title;
  item.querySelector(".toggle-form").action = base + "/toggle";
  item.querySelector('input[type="checkbox"]').checked = Boolean(task.done);
  item.querySelector(".task-title").textContent = task.title;
  item.querySelector(".delete-form").action = base + "/delete";
  return item;
}

document.addEventListener("click", function (event) {
  var button = event.target.closest(".edit-button");
  if (!button) {
    return;
  }
  var item = button.closest(".task-item");
  var slot = item.querySelector(".edit-slot");
  var input = slot.querySelector(".edit-title");
  if (!slot.hidden) {
    slot.requestSubmit();
    return;
  }
  document.querySelectorAll(".edit-slot").forEach(function (other) {
    if (other !== slot) {
      other.hidden = true;
    }
  });
  input.value = item.querySelector(".task-title").textContent;
  slot.hidden = false;
  input.focus();
  input.setSelectionRange(input.value.length, input.value.length);
});

document.querySelector(".field-group").addEventListener("pointerleave", function () {
  hideTip();
});

titleInput.addEventListener("input", function () {
  hideTip();
  placeCaret();
});

["keyup", "click", "focus", "select"].forEach(function (eventName) {
  titleInput.addEventListener(eventName, placeCaret);
});

titleInput.addEventListener("blur", function () {
  caret.hidden = true;
});

document.addEventListener("selectionchange", function () {
  if (document.activeElement === titleInput) {
    placeCaret();
  }
});

document.addEventListener("pointerdown", function (event) {
  if (tip.hidden || addForm.contains(event.target)) {
    return;
  }
  hideTip();
});

addForm.addEventListener("submit", function (event) {
  event.preventDefault();
  var title = new FormData(addForm).get("title");
  if (!String(title || "").trim()) {
    showTip("warn", "Внимание", "Заполните это поле");
    titleInput.focus();
    return;
  }
  hideTip("warn");
  fetch("/tasks", {
    method: "POST",
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json"
    },
    body: JSON.stringify({ title: title })
  }).then(function (response) {
    if (!response.ok) {
      return detailFrom(response).then(function (message) {
        showError(message);
      });
    }
    return response.json().then(function (task) {
      showError("");
      addForm.reset();
      list.appendChild(taskRow(task));
      updateCount();
      titleInput.focus();
    });
  }).catch(function () {
    showError(NETWORK_ERROR);
  });
});

document.addEventListener("change", function (event) {
  var input = event.target;
  if (!input || input.type !== "checkbox" || !input.form || !input.form.classList.contains("toggle-form")) {
    return;
  }
  toggleTask(input.form);
});

document.addEventListener("submit", function (event) {
  var form = event.target;
  if (!form || form.id === "add-form") {
    return;
  }
  if (form.classList.contains("edit-slot")) {
    event.preventDefault();
    var editItem = form.closest(".task-item");
    var editInput = form.querySelector(".edit-title");
    fetch(form.action, {
      method: "POST",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json"
      },
      body: JSON.stringify({ title: editInput.value })
    }).then(function (response) {
      if (!response.ok) {
        return detailFrom(response).then(showError);
      }
      return response.json().then(function (task) {
        showError("");
        editItem.querySelector(".task-title").textContent = task.title;
        form.hidden = true;
      });
    }).catch(function () {
      showError(NETWORK_ERROR);
    });
    return;
  }
  if (form.classList.contains("toggle-form")) {
    event.preventDefault();
    toggleTask(form);
    return;
  }
  if (!form.classList.contains("delete-form")) {
    return;
  }
  event.preventDefault();
  fetch(form.action, {
    method: "POST",
    headers: { Accept: "application/json" }
  }).then(function (response) {
    if (!response.ok) {
      return detailFrom(response).then(showError);
    }
    showError("");
    form.closest(".task-item").remove();
    updateCount();
  }).catch(function () {
    showError(NETWORK_ERROR);
  });
});

export { showError };
