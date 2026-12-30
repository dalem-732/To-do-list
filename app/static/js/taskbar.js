import { fitTaskList, hideWindow, mountWindows, showWindow } from "./windows.js";

document.querySelectorAll(".taskbar-button").forEach(function (button) {
  button.addEventListener("click", function () {
    var win = document.getElementById(button.dataset.target);
    if (!win) {
      return;
    }
    if (!win.hidden && win.classList.contains("is-active")) {
      hideWindow(win);
      return;
    }
    showWindow(win);
  });
});

mountWindows();
window.addEventListener("resize", fitTaskList);
