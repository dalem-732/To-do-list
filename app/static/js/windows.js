import { list, status } from "./tasks.js";

var windowDrag = null;
var windowHomes = [];

function bringToFront(win) {
  var windows = Array.prototype.slice.call(document.querySelectorAll(".win[data-window]"));
  windows.sort(function (a, b) {
    return (parseInt(a.style.zIndex, 10) || 0) - (parseInt(b.style.zIndex, 10) || 0);
  });
  var z = 10;
  windows.forEach(function (other) {
    if (other === win) {
      return;
    }
    other.style.zIndex = String(z);
    z += 1;
    other.classList.remove("is-active");
  });
  win.style.zIndex = String(z);
  win.classList.add("is-active");
  var button = document.querySelector('.taskbar-button[data-target="' + win.id + '"]');
  document.querySelectorAll(".taskbar-button").forEach(function (item) {
    item.classList.toggle("is-active", item === button && !win.hidden);
  });
}

function rememberWindow(win) {
  win.dataset.left = win.style.left;
  win.dataset.top = win.style.top;
  win.dataset.width = win.style.width;
  win.dataset.height = win.style.height;
}

function restoreWindowBox(win) {
  win.classList.remove("is-maximized");
  win.style.left = win.dataset.left || win.style.left;
  win.style.top = win.dataset.top || win.style.top;
  win.style.width = win.dataset.width || win.style.width;
  win.style.height = win.dataset.height || "";
  var maximize = win.querySelector('[data-action="maximize"]');
  if (maximize) {
    maximize.setAttribute("aria-label", "Развернуть");
  }
  fitTaskList();
}

function fitTaskList() {
  var win = document.getElementById("window-task-list");
  if (!win) {
    return;
  }
  if (win.classList.contains("is-maximized")) {
    list.style.maxHeight = "";
    return;
  }
  var homeTop = null;
  windowHomes.forEach(function (home) {
    if (home.id === "window-task-list") {
      homeTop = home.top;
    }
  });
  if (homeTop === null) {
    return;
  }
  var title = win.querySelector(".win-title");
  var body = win.querySelector(".win-body");
  var bodyStyle = getComputedStyle(body);
  var winStyle = getComputedStyle(win);
  var pad = parseFloat(bodyStyle.paddingTop) + parseFloat(bodyStyle.paddingBottom);
  var winPad = parseFloat(winStyle.paddingTop) + parseFloat(winStyle.paddingBottom);
  var statusSpace = status.offsetHeight + 12;
  var available = window.innerHeight - 40 - homeTop - title.offsetHeight - pad - winPad - statusSpace - 8;
  list.style.maxHeight = Math.max(72, Math.floor(available)) + "px";
}

function maximizeWindow(win) {
  if (!win.classList.contains("is-maximized")) {
    rememberWindow(win);
    win.classList.add("is-maximized");
    win.style.left = "0px";
    win.style.top = "0px";
    win.style.width = "100vw";
    win.style.height = "calc(100vh - 40px)";
    win.querySelector('[data-action="maximize"]').setAttribute("aria-label", "Восстановить");
    list.style.maxHeight = "";
  } else {
    restoreWindowBox(win);
  }
  win.hidden = false;
  bringToFront(win);
  fitTaskList();
}

function showWindow(win) {
  win.hidden = false;
  bringToFront(win);
}

function hideWindow(win) {
  win.hidden = true;
  var button = document.querySelector('.taskbar-button[data-target="' + win.id + '"]');
  if (button) {
    button.classList.remove("is-active");
  }
}

function applyHome(win, home, index) {
  win.classList.remove("is-maximized");
  win.hidden = false;
  win.style.position = "fixed";
  win.style.left = home.left + "px";
  win.style.top = home.top + "px";
  win.style.width = home.width + "px";
  win.style.height = "";
  win.style.margin = "0";
  win.style.zIndex = String(10 + index);
  win.classList.toggle("is-active", index === 0);
  var maximize = win.querySelector('[data-action="maximize"]');
  if (maximize) {
    maximize.setAttribute("aria-label", "Развернуть");
  }
  var button = document.querySelector('.taskbar-button[data-target="' + win.id + '"]');
  if (button) {
    button.classList.add("is-active");
  }
}

function mountWindows() {
  windowHomes = [];
  document.querySelectorAll(".win[data-window]").forEach(function (win) {
    var rect = win.getBoundingClientRect();
    windowHomes.push({
      id: win.id,
      left: rect.left,
      top: rect.top,
      width: rect.width
    });
  });
  resetWindows();
}

function resetWindows() {
  document.querySelectorAll(".win[data-window]").forEach(function (win, index) {
    var home = windowHomes[index];
    if (!home) {
      return;
    }
    applyHome(win, home, index);
  });
  list.style.maxHeight = "";
  fitTaskList();
}

document.querySelectorAll(".win[data-window]").forEach(function (win) {
  var title = win.querySelector(".win-title");
  title.addEventListener("pointerdown", function (event) {
    if (event.button !== 0 || event.target.closest(".win-control")) {
      return;
    }
    if (win.classList.contains("is-maximized")) {
      return;
    }
    var rect = win.getBoundingClientRect();
    windowDrag = {
      win: win,
      dx: event.clientX - rect.left,
      dy: event.clientY - rect.top
    };
    bringToFront(win);
    title.setPointerCapture(event.pointerId);
  });
  title.addEventListener("pointermove", function (event) {
    if (!windowDrag || windowDrag.win !== win) {
      return;
    }
    var maxLeft = window.innerWidth - 120;
    var maxTop = window.innerHeight - 80;
    var left = Math.min(Math.max(0, event.clientX - windowDrag.dx), maxLeft);
    var top = Math.min(Math.max(0, event.clientY - windowDrag.dy), maxTop);
    win.style.left = left + "px";
    win.style.top = top + "px";
  });
  title.addEventListener("pointerup", function () {
    windowDrag = null;
  });
  title.addEventListener("dblclick", function (event) {
    if (event.target.closest(".win-control")) {
      return;
    }
    maximizeWindow(win);
  });
  win.querySelectorAll(".win-control").forEach(function (control) {
    control.addEventListener("click", function (event) {
      event.stopPropagation();
      var action = control.dataset.action;
      if (action === "close" || action === "minimize") {
        hideWindow(win);
        return;
      }
      if (action === "maximize") {
        maximizeWindow(win);
      }
    });
  });
});


export { fitTaskList, hideWindow, mountWindows, resetWindows, showWindow };
