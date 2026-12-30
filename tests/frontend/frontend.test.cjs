const assert = require("node:assert/strict");
const test = require("node:test");
const puppeteer = require("puppeteer-core");

const base = process.env.TODO_BASE_URL || "http://127.0.0.1:8765";
const chrome = process.env.CHROME_PATH || "/usr/bin/google-chrome";

let browser;

test.before(async () => {
  browser = await puppeteer.launch({ executablePath: chrome, headless: true, args: ["--no-sandbox", "--disable-gpu"] });
});

test.after(async () => {
  await browser.close();
});

async function openPage(context) {
  const page = await context.newPage();
  page.on("dialog", (dialog) => dialog.accept());
  await page.goto(base + "/", { waitUntil: "networkidle0" });
  return page;
}

async function titles(page) {
  return page.$$eval("#task-list .task-item", (items) =>
    items.map((item) => ({ title: item.querySelector(".task-title").textContent, done: item.classList.contains("done") }))
  );
}

async function waitForTitles(page, expected) {
  await page.waitForFunction(
    (want) => {
      const got = Array.from(document.querySelectorAll("#task-list .task-item")).map((item) => item.querySelector(".task-title").textContent);
      return JSON.stringify(got) === JSON.stringify(want);
    },
    { timeout: 5000 },
    expected
  );
}

async function errorText(page, selector) {
  return page.$eval(selector, (el) => (el.hidden ? "" : el.textContent));
}

async function addTask(page, title) {
  await page.click("#title");
  await page.type("#title", title);
  await page.click("#add-form button[type=submit]");
}

async function openAccount(page) {
  await page.$eval("#profile-button", (el) => el.dispatchEvent(new MouseEvent("dblclick", { bubbles: true, cancelable: true })));
  await page.waitForSelector("#account-modal:not([hidden])");
}

test("add, toggle, edit and delete tasks", async () => {
  const context = await browser.createBrowserContext();
  const page = await openPage(context);
  await addTask(page, "Первая");
  await waitForTitles(page, ["Первая"]);
  await addTask(page, "Вторая");
  await waitForTitles(page, ["Первая", "Вторая"]);
  assert.equal(await page.$eval("#status-count", (el) => el.textContent), "Задач: 2");

  await page.click("#task-list .task-item:first-child .checkbox input");
  await page.waitForFunction(() => document.querySelector("#task-list .task-item:first-child").classList.contains("done"));

  const second = await page.$("#task-list .task-item:nth-child(2)");
  await second.$eval(".edit-button", (el) => el.click());
  const input = await page.$("#task-list .task-item:nth-child(2) .edit-title");
  await input.click({ clickCount: 3 });
  await input.type("Вторая изменена");
  await input.press("Enter");
  await waitForTitles(page, ["Первая", "Вторая изменена"]);

  await page.reload({ waitUntil: "networkidle0" });
  assert.deepEqual(await titles(page), [
    { title: "Первая", done: true },
    { title: "Вторая изменена", done: false },
  ]);

  await page.click("#task-list .task-item:first-child .delete-form button");
  await waitForTitles(page, ["Вторая изменена"]);
  await page.click("#task-list .task-item:first-child .delete-form button");
  await waitForTitles(page, []);
  assert.equal(await page.$eval("#empty", (el) => el.hidden), false);
  await context.close();
});

test("register, logout and login keep account tasks", async () => {
  const context = await browser.createBrowserContext();
  const page = await openPage(context);
  await addTask(page, "Гостевая");
  await waitForTitles(page, ["Гостевая"]);
  const login = "user_" + Date.now();

  await openAccount(page);
  await page.click("#show-register");
  await page.type("#register-name", login);
  await page.type("#register-password", "secret-pass");
  await page.click("#register-form button[type=submit]");
  await page.waitForFunction(() => document.getElementById("account-modal").hidden);
  await waitForTitles(page, ["Гостевая"]);

  await openAccount(page);
  await page.waitForSelector("#cabinet-view:not([hidden])");
  assert.equal(await page.$eval("#cabinet-login", (el) => el.textContent), login);
  await page.click("#logout-button");
  await waitForTitles(page, []);
  await page.$eval(".account-backdrop", (el) => el.click());
  await page.waitForFunction(() => document.getElementById("account-modal").hidden);

  await openAccount(page);
  await page.type("#login-name", login);
  await page.type("#login-password", "wrong-password");
  await page.click("#login-form button[type=submit]");
  await page.waitForFunction(() => !document.getElementById("account-error").hidden);
  assert.equal(await errorText(page, "#account-error"), "Неверный логин или пароль.");

  await page.$eval("#login-password", (el) => (el.value = ""));
  await page.type("#login-password", "secret-pass");
  await page.click("#login-form button[type=submit]");
  await page.waitForFunction(() => document.getElementById("account-modal").hidden);
  await waitForTitles(page, ["Гостевая"]);
  await context.close();
});

async function mockStatus(page, status) {
  await page.setRequestInterception(true);
  page.on("request", (request) => {
    if (request.url().includes("/tasks") && request.method() === "POST") {
      request.respond({ status, contentType: "application/json", body: JSON.stringify({ detail: "x" }) });
    } else {
      request.continue();
    }
  });
}

test("rate limit and server errors get their own messages", async () => {
  const context = await browser.createBrowserContext();
  const page = await openPage(context);
  await mockStatus(page, 429);
  await addTask(page, "Лимит");
  await page.waitForFunction(() => !document.getElementById("error").hidden);
  assert.equal(await errorText(page, "#error"), "Слишком много запросов. Подождите немного и попробуйте снова.");
  await context.close();

  const context2 = await browser.createBrowserContext();
  const page2 = await openPage(context2);
  await mockStatus(page2, 503);
  await addTask(page2, "Сервер");
  await page2.waitForFunction(() => !document.getElementById("error").hidden);
  assert.equal(await errorText(page2, "#error"), "Сервер временно недоступен. Попробуйте позже.");
  await context2.close();
});

test("network failure shows the connection message", async () => {
  const context = await browser.createBrowserContext();
  const page = await openPage(context);
  await page.setRequestInterception(true);
  page.on("request", (request) => {
    if (request.url().includes("/tasks") && request.method() === "POST") {
      request.abort("internetdisconnected");
    } else {
      request.continue();
    }
  });
  await addTask(page, "Без сети");
  await page.waitForFunction(() => !document.getElementById("error").hidden);
  assert.equal(await errorText(page, "#error"), "Нет соединения с сервером. Проверьте интернет и попробуйте ещё раз.");
  await context.close();
});

test("login rate limit is shown in the account window", async () => {
  const context = await browser.createBrowserContext();
  const page = await openPage(context);
  await page.setRequestInterception(true);
  page.on("request", (request) => {
    if (request.url().includes("/auth/login")) {
      request.respond({ status: 429, contentType: "text/plain", body: "too many requests" });
    } else {
      request.continue();
    }
  });
  await openAccount(page);
  await page.type("#login-name", "someone");
  await page.type("#login-password", "secret-pass");
  await page.click("#login-form button[type=submit]");
  await page.waitForFunction(() => !document.getElementById("account-error").hidden);
  assert.equal(await errorText(page, "#account-error"), "Слишком много запросов. Подождите немного и попробуйте снова.");
  await context.close();
});
