const messages = document.querySelector("#messages");
const form = document.querySelector("#chat-form");
const input = document.querySelector("#message-input");
const taskList = document.querySelector("#task-list");
const taskCount = document.querySelector("#task-count");
const refresh = document.querySelector("#refresh");
const status = document.querySelector("#status");
const viewTitle = document.querySelector("#view-title");
const menuView = document.querySelector("#menu-view");
const loveScore = document.querySelector("#love-score");
const moodScore = document.querySelector("#mood-score");
const coinCount = document.querySelector("#coin-count");
const taskMission = document.querySelector("#task-mission");
const taskMissionBar = document.querySelector("#task-mission-bar");
const navButtons = document.querySelectorAll("[data-view]");

const state = {
  coins: Number.parseInt(localStorage.getItem("coins") || "1250", 10),
  album: JSON.parse(localStorage.getItem("album") || "[]"),
  compactMode: localStorage.getItem("compactMode") === "1",
  currentTasks: [],
  currentView: "talk",
};

const activities = {
  game: {
    love: 4,
    message: "ชวนยูนาเล่นเกมทายใจแบบสั้น ๆ",
    memory: "เล่นเกมทายใจกับยูนา",
  },
  date: {
    love: 6,
    message: "ชวนยูนาไปเดทในเมืองกลางคืนแบบสุภาพ",
    memory: "เดทกลางคืนกับยูนา",
  },
  photo: {
    love: 3,
    message: "ขอถ่ายรูปคู่กับยูนาในห้อง pixel art",
    memory: "รูปถ่ายคู่กับยูนา",
  },
  music: {
    love: 3,
    message: "ชวนยูนาฟังเพลงน่ารัก ๆ ด้วยกัน",
    memory: "ฟังเพลงกับยูนา",
  },
};

function addMessage(text, sender) {
  const bubble = document.createElement("div");
  bubble.className = `message ${sender}`;
  bubble.textContent = text;
  messages.appendChild(bubble);
  messages.scrollTop = messages.scrollHeight;
  if (sender === "bot" && text.length > 24) {
    saveMemory(text);
  }
}

async function sendMessage(text) {
  addMessage(text, "user");
  const response = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message: text }),
  });
  const data = await response.json();
  addMessage(data.reply, "bot");
  bumpAffection(text);
  await loadTasks();
  if (state.currentView !== "talk") {
    renderView(state.currentView);
  }
}

async function loadTasks() {
  const response = await fetch("/api/tasks");
  const data = await response.json();
  taskCount.textContent = data.tasks.length;
  state.currentTasks = data.tasks;
  updateGameStats(data.tasks);
  taskList.innerHTML = "";

  if (!data.tasks.length) {
    const empty = document.createElement("p");
    empty.className = "empty";
    empty.textContent = "ยังไม่มีงาน ลองพิมพ์ในแชทว่า เพิ่มงาน ซื้อของ พรุ่งนี้ 18:00";
    taskList.appendChild(empty);
    return;
  }

  for (const task of data.tasks) {
    const item = document.createElement("article");
    item.className = `task ${task.done ? "done" : ""}`;

    const title = document.createElement("p");
    title.className = "task-title";
    title.textContent = `#${task.id} ${task.title}`;

    const meta = document.createElement("p");
    meta.className = "task-meta";
    const status = task.done ? "เสร็จแล้ว" : "รอทำ";
    const due = task.due_at ? ` · ${formatDate(task.due_at)}` : "";
    meta.textContent = `${status}${due}`;

    item.append(title, meta);
    taskList.appendChild(item);
  }
}

function updateGameStats(tasks) {
  const done = tasks.filter((task) => task.done).length;
  const total = tasks.length;
  const love = Math.min(100, 78 + total * 2 + done);
  const mood = Math.min(100, 62 + done * 4);
  loveScore.textContent = love;
  moodScore.textContent = mood;
  taskMission.textContent = `${Math.min(total, 1)}/1`;
  taskMissionBar.style.width = total ? "100%" : "0%";
  const earned = total * 30 + done * 50;
  coinCount.textContent = new Intl.NumberFormat("en-US").format(state.coins + earned);
}

function bumpAffection(text) {
  if (!/(จีบ|รัก|ชอบ|เหนื่อย|ปลอบ|ชม)/i.test(text)) return;
  const current = Number.parseInt(loveScore.textContent, 10) || 78;
  loveScore.textContent = Math.min(100, current + 1);
}

async function runActivity(name) {
  const activity = activities[name];
  if (!activity) return;
  loveScore.textContent = Math.min(100, (Number.parseInt(loveScore.textContent, 10) || 78) + activity.love);
  saveMemory(`${activity.memory} · ${new Date().toLocaleString("th-TH")}`);
  setView("talk");
  await sendMessage(activity.message);
}

function saveMemory(text) {
  const memory = {
    id: crypto.randomUUID ? crypto.randomUUID() : String(Date.now()),
    text,
    createdAt: new Date().toISOString(),
  };
  state.album = [memory, ...state.album.filter((item) => item.text !== text)].slice(0, 12);
  localStorage.setItem("album", JSON.stringify(state.album));
}

function setView(view) {
  state.currentView = view;
  navButtons.forEach((button) => {
    button.classList.toggle("active", button.dataset.view === view);
  });
  messages.classList.toggle("hidden", view !== "talk");
  menuView.classList.toggle("hidden", view === "talk");
  form.classList.toggle("hidden", view !== "talk");
  document.querySelector(".chat-actions").classList.toggle("hidden", view !== "talk");
  renderView(view);
}

function renderView(view) {
  const titles = {
    talk: "คุยกับยูนา",
    gift: "ส่งของขวัญ",
    schedule: "ตารางงาน",
    album: "อัลบั้มความทรงจำ",
    rank: "อันดับความสนิท",
    shop: "ร้านค้า",
    settings: "ตั้งค่า",
  };
  viewTitle.textContent = titles[view] || "คุยกับยูนา";
  if (view === "talk") return;
  const renderers = {
    gift: renderGiftView,
    schedule: renderScheduleView,
    album: renderAlbumView,
    rank: renderRankView,
    shop: renderShopView,
    settings: renderSettingsView,
  };
  menuView.innerHTML = "";
  renderers[view]?.();
}

function renderGiftView() {
  const gifts = [
    { name: "ดอกไม้พิกเซล", cost: 80, love: 3, message: "ฉันให้ดอกไม้พิกเซลยูนาแบบน่ารัก ๆ" },
    { name: "ชานมชมพู", cost: 120, love: 5, message: "ฉันซื้อชานมชมพูให้ยูนา" },
    { name: "ดาวในขวดแก้ว", cost: 220, love: 9, message: "ฉันให้ดาวในขวดแก้วยูนา เป็นของขวัญพิเศษ" },
    { name: "ตั๋วเดทกลางคืน", cost: 350, love: 14, message: "ชวนยูนาไปเดทกลางคืนแบบสุภาพ" },
  ];
  menuView.innerHTML = `<div class="view-grid">${gifts
    .map(
      (gift, index) => `
        <article class="view-card">
          <h3>${gift.name}</h3>
          <p>ราคา ${gift.cost} เหรียญ · +${gift.love} ความสนิท</p>
          <button type="button" data-gift="${index}">ส่งของขวัญ</button>
        </article>`,
    )
    .join("")}</div>`;
  menuView.querySelectorAll("[data-gift]").forEach((button) => {
    button.addEventListener("click", async () => {
      const gift = gifts[Number(button.dataset.gift)];
      if (state.coins < gift.cost) {
        addSystemNotice("เหรียญยังไม่พอค่ะ ลองคุยกับยูนาหรือทำภารกิจก่อนนะคะ");
        return;
      }
      state.coins -= gift.cost;
      localStorage.setItem("coins", String(state.coins));
      coinCount.textContent = new Intl.NumberFormat("en-US").format(state.coins);
      loveScore.textContent = Math.min(100, (Number.parseInt(loveScore.textContent, 10) || 78) + gift.love);
      await sendMessage(gift.message);
    });
  });
}

function renderScheduleView() {
  const tasks = state.currentTasks;
  if (!tasks.length) {
    menuView.innerHTML = `
      <div class="view-card">
        <h3>ยังไม่มีตารางงาน</h3>
        <p>กดปุ่มเพิ่มงาน หรือพิมพ์ว่า เพิ่มงาน ซื้อกาแฟ พรุ่งนี้ 09:00</p>
        <button type="button" id="sample-task">เพิ่มงานตัวอย่าง</button>
      </div>`;
    menuView.querySelector("#sample-task").addEventListener("click", () => sendMessage("เพิ่มงาน ซื้อกาแฟ พรุ่งนี้ 09:00"));
    return;
  }
  menuView.innerHTML = `<div class="view-list">${tasks
    .map(
      (task) => `
        <article class="task ${task.done ? "done" : ""}">
          <div>
            <p class="task-title">#${task.id} ${task.title}</p>
            <p class="task-meta">${task.done ? "เสร็จแล้ว" : "รอทำ"}${task.due_at ? ` · ${formatDate(task.due_at)}` : ""}</p>
          </div>
          <button type="button" data-done="${task.id}">เสร็จ</button>
          <button type="button" data-delete="${task.id}">ลบ</button>
        </article>`,
    )
    .join("")}</div>`;
  menuView.querySelectorAll("[data-done]").forEach((button) => {
    button.addEventListener("click", () => sendMessage(`เสร็จ ${button.dataset.done}`));
  });
  menuView.querySelectorAll("[data-delete]").forEach((button) => {
    button.addEventListener("click", () => sendMessage(`ลบ ${button.dataset.delete}`));
  });
}

function renderAlbumView() {
  if (!state.album.length) {
    menuView.innerHTML = `
      <div class="view-card">
        <h3>ยังไม่มีโมเมนต์</h3>
        <p>คุยกับยูนาแล้วคำตอบน่ารัก ๆ จะถูกเก็บไว้ที่นี่โดยอัตโนมัติค่ะ</p>
      </div>`;
    return;
  }
  menuView.innerHTML = `<div class="view-list">${state.album
    .map(
      (item) => `
        <article class="view-card">
          <h3>${new Intl.DateTimeFormat("th-TH", { dateStyle: "medium", timeStyle: "short" }).format(new Date(item.createdAt))}</h3>
          <p>${item.text}</p>
        </article>`,
    )
    .join("")}</div>`;
}

function renderRankView() {
  const love = Number.parseInt(loveScore.textContent, 10) || 78;
  const mood = Number.parseInt(moodScore.textContent, 10) || 62;
  const rank = love >= 95 ? "S" : love >= 85 ? "A" : love >= 70 ? "B" : "C";
  menuView.innerHTML = `
    <div class="view-grid">
      <article class="view-card"><h3>อันดับปัจจุบัน</h3><p>Rank ${rank} · ความสนิท ${love}/100</p></article>
      <article class="view-card"><h3>อารมณ์ยูนา</h3><p>${mood}/100 · ยิ่งคุยดี ยิ่งเพิ่มค่ะ</p></article>
      <article class="view-card"><h3>งานที่ดูแล</h3><p>${state.currentTasks.length} รายการ · เสร็จ ${state.currentTasks.filter((task) => task.done).length} รายการ</p></article>
      <article class="view-card"><h3>เหรียญ</h3><p>${coinCount.textContent} เหรียญ</p></article>
    </div>`;
}

function renderShopView() {
  const items = [
    { name: "แพ็กหัวใจ", cost: 100, detail: "+3 ความสนิท", love: 3 },
    { name: "พื้นหลังค่ำคืน", cost: 180, detail: "เก็บเป็นของแต่งห้อง", love: 2 },
    { name: "ของเล่นแมว", cost: 220, detail: "+5 อารมณ์ดี", love: 4 },
    { name: "บัตรเดทพิเศษ", cost: 420, detail: "+10 ความสนิท", love: 10 },
  ];
  menuView.innerHTML = `<div class="view-grid">${items
    .map(
      (item, index) => `
        <article class="view-card">
          <h3>${item.name}</h3>
          <p>${item.detail} · ${item.cost} เหรียญ</p>
          <button type="button" data-shop="${index}">ซื้อ</button>
        </article>`,
    )
    .join("")}</div>`;
  menuView.querySelectorAll("[data-shop]").forEach((button) => {
    button.addEventListener("click", () => {
      const item = items[Number(button.dataset.shop)];
      if (state.coins < item.cost) {
        addSystemNotice("เหรียญยังไม่พอค่ะ คุยกับยูนาหรือทำภารกิจก่อนนะคะ");
        return;
      }
      state.coins -= item.cost;
      localStorage.setItem("coins", String(state.coins));
      coinCount.textContent = new Intl.NumberFormat("en-US").format(state.coins);
      loveScore.textContent = Math.min(100, (Number.parseInt(loveScore.textContent, 10) || 78) + item.love);
      addSystemNotice(`ซื้อ ${item.name} แล้วค่ะ`);
    });
  });
}

function renderSettingsView() {
  menuView.innerHTML = `
    <div class="view-card">
      <h3>ตั้งค่าประสบการณ์</h3>
      <label class="setting-row"><span>โหมด UI กระชับ</span><input id="compact-toggle" type="checkbox" ${state.compactMode ? "checked" : ""}></label>
      <label class="setting-row"><span>ล้างอัลบั้มความทรงจำ</span><button id="clear-album" type="button">ล้าง</button></label>
      <label class="setting-row"><span>รีเซ็ตเหรียญ</span><button id="reset-coins" type="button">รีเซ็ต</button></label>
    </div>`;
  menuView.querySelector("#compact-toggle").addEventListener("change", (event) => {
    state.compactMode = event.target.checked;
    localStorage.setItem("compactMode", state.compactMode ? "1" : "0");
    document.body.classList.toggle("compact-mode", state.compactMode);
  });
  menuView.querySelector("#clear-album").addEventListener("click", () => {
    state.album = [];
    localStorage.setItem("album", "[]");
    renderAlbumView();
  });
  menuView.querySelector("#reset-coins").addEventListener("click", () => {
    state.coins = 1250;
    localStorage.setItem("coins", String(state.coins));
    coinCount.textContent = "1,250";
  });
}

function addSystemNotice(text) {
  if (state.currentView !== "talk") {
    menuView.insertAdjacentHTML("afterbegin", `<div class="view-card"><p>${text}</p></div>`);
    return;
  }
  addMessage(text, "bot");
}

async function loadStatus() {
  const response = await fetch("/api/status");
  const data = await response.json();
  const freeMode = ["free", "ollama", "local"].includes(data.provider);
  status.classList.toggle("ready", data.ai_configured || data.free_ready);
  status.classList.toggle("offline", !data.ai_configured && !data.free_ready);
  if (freeMode) {
    status.textContent = data.free_ready ? `free: ${data.free_model}` : `pull ${data.free_model}`;
  } else {
    status.textContent = data.ai_configured ? data.model : "API key needed";
  }
}

function formatDate(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return new Intl.DateTimeFormat("th-TH", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  input.focus();
  try {
    await sendMessage(text);
  } catch (error) {
    addMessage("มีปัญหาในการเชื่อมต่อ backend ค่ะ", "bot");
  }
});

refresh.addEventListener("click", async () => {
  await sendMessage("ดูงานทั้งหมด");
});

document.querySelectorAll(".quick-action").forEach((button) => {
  button.addEventListener("click", async () => {
    if (button.dataset.activity) {
      await runActivity(button.dataset.activity);
      return;
    }
    if (button.dataset.view && !button.dataset.message) {
      setView(button.dataset.view);
      return;
    }
    if (button.dataset.view) {
      setView(button.dataset.view);
    }
    const text = button.dataset.message;
    if (!text) return;
    await sendMessage(text);
  });
});

navButtons.forEach((button) => {
  button.addEventListener("click", () => setView(button.dataset.view));
});

addMessage(
  "สวัสดีค่ะ ฉันเป็นเลขาสาวส่วนตัวสายจีบแบบ free AI agent แล้ว ถ้ามี Ollama ฉันจะใช้โมเดล local ให้ ถ้ายังไม่มีฉันก็ยังช่วยงานพื้นฐานกับคุยโหมดน่ารักได้ ลองถามว่า `จีบฉันหน่อย` หรือสั่ง `เพิ่มงาน ซื้อของ พรุ่งนี้ 18:00` ได้เลยค่ะ",
  "bot",
);
loadStatus();
loadTasks();
document.body.classList.toggle("compact-mode", state.compactMode);
