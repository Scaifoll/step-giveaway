const statusEl = document.getElementById("status");
const titleEl = document.getElementById("title");
const descriptionEl = document.getElementById("description");
const joinBtn = document.getElementById("joinBtn");

const tabJoin = document.getElementById("tabJoin");
const tabAdmin = document.getElementById("tabAdmin");
const joinSection = document.getElementById("joinSection");
const adminSection = document.getElementById("adminSection");

const adminTitle = document.getElementById("adminTitle");
const adminDescription = document.getElementById("adminDescription");
const adminEndsAt = document.getElementById("adminEndsAt");
const adminPhotoUrl = document.getElementById("adminPhotoUrl");
const adminAnnounceToggle = document.getElementById("adminAnnounce");
const adminCreateBtn = document.getElementById("adminCreateBtn");
const adminCreateStatus = document.getElementById("adminCreateStatus");
const adminRefreshBtn = document.getElementById("adminRefreshBtn");
const adminList = document.getElementById("adminList");
const adminStatus = document.getElementById("adminStatus");
const adminNotice = document.getElementById("adminNotice");

const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
if (tg) {
  tg.expand();
  tg.ready();
}

let activeGiveawayId = null;
let targetGiveawayId = null;
let isAdmin = false;

function reportError(err) {
  const message = err && err.message ? err.message : "Unexpected error";
  if (statusEl) {
    statusEl.textContent = message;
    statusEl.className = "status error";
  }
  if (adminStatus) {
    adminStatus.textContent = message;
    adminStatus.className = "status error";
  }
}

window.addEventListener("error", (event) => {
  reportError(event.error || new Error(event.message));
});

window.addEventListener("unhandledrejection", (event) => {
  reportError(event.reason || new Error("Unhandled promise rejection"));
});

function parseStartParam() {
  if (!tg || !tg.initDataUnsafe || !tg.initDataUnsafe.start_param) return null;
  const raw = String(tg.initDataUnsafe.start_param);
  const match = raw.match(/(\d+)/);
  if (match) return Number(match[1]);
  return null;
}

function setJoinStatus(message, type) {
  if (!statusEl) return;
  statusEl.textContent = message;
  statusEl.className = "status" + (type ? " " + type : "");
}

function setAdminStatus(message, type) {
  if (!adminStatus) return;
  adminStatus.textContent = message;
  adminStatus.className = "status" + (type ? " " + type : "");
}

function setCreateStatus(message, type) {
  if (!adminCreateStatus) return;
  adminCreateStatus.textContent = message;
  adminCreateStatus.className = "status" + (type ? " " + type : "");
}

function setAdminNotice(message, type) {
  if (!adminNotice) return;
  adminNotice.textContent = message;
  adminNotice.className = "status" + (type ? " " + type : "");
}

function showTab(name) {
  const adminActive = name === "admin";
  tabJoin.classList.toggle("active", !adminActive);
  tabAdmin.classList.toggle("active", adminActive);
  joinSection.classList.toggle("hidden", adminActive);
  adminSection.classList.toggle("hidden", !adminActive);
}

async function apiPost(path, body) {
  if (!tg || !tg.initData) {
    throw new Error("OPEN_IN_TELEGRAM");
  }
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...body, initData: tg.initData }),
  });
  const data = await res.json();
  if (!res.ok) {
    const msg = data && data.detail ? data.detail : "Request failed";
    const err = new Error(msg);
    err.status = res.status;
    throw err;
  }
  return data;
}

async function loadActive() {
  targetGiveawayId = parseStartParam();
  setJoinStatus("Loading giveaway...");
  joinBtn.disabled = true;

  if (targetGiveawayId) {
    const res = await fetch(`/api/giveaway/${targetGiveawayId}`, { cache: "no-store" });
    if (!res.ok) {
      titleEl.textContent = "Giveaway not found";
      descriptionEl.textContent = "Please check back later.";
      setJoinStatus("");
      return;
    }
    const data = await res.json();
    activeGiveawayId = data.id;
    titleEl.textContent = data.title;
    descriptionEl.textContent = data.description;
    setJoinStatus("Tap Join to participate.");
    joinBtn.disabled = false;
    return;
  }

  const res = await fetch("/api/active", { cache: "no-store" });
  const data = await res.json();

  if (!data.active) {
    titleEl.textContent = "No active giveaway";
    descriptionEl.textContent = "Please check back later.";
    setJoinStatus("");
    return;
  }

  activeGiveawayId = data.giveaway.id;
  titleEl.textContent = data.giveaway.title;
  descriptionEl.textContent = data.giveaway.description;
  setJoinStatus("Tap Join to participate.");
  joinBtn.disabled = false;
}

async function joinGiveaway() {
  if (!tg || !tg.initData) {
    setJoinStatus("This page must be opened from Telegram.", "error");
    return;
  }

  joinBtn.disabled = true;
  setJoinStatus("Submitting...");

  const res = await fetch("/api/join", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      initData: tg.initData,
      giveawayId: activeGiveawayId,
    }),
  });

  const data = await res.json();
  if (!res.ok) {
    const msg = data && data.detail ? data.detail : "Failed to join";
    setJoinStatus(msg, "error");
    joinBtn.disabled = false;
    return;
  }

  if (data.joined) {
    setJoinStatus("You are in! Good luck.", "success");
  } else {
    setJoinStatus("You already joined this giveaway.", "info");
  }
  joinBtn.disabled = true;
}

async function checkAdmin() {
  if (!tg || !tg.initData) {
    setAdminStatus("Open this tab inside Telegram.", "error");
    setAdminNotice("Open this tab inside Telegram.", "error");
    adminCreateBtn.disabled = true;
    adminRefreshBtn.disabled = true;
    return;
  }
  try {
    await apiPost("/api/admin/check", {});
    isAdmin = true;
    adminCreateBtn.disabled = false;
    adminRefreshBtn.disabled = false;
    setAdminNotice("Админ доступ подтвержден.", "success");
  } catch (err) {
    isAdmin = false;
    setAdminStatus("Admin access required.", "error");
    setAdminNotice("Нет доступа администратора.", "error");
    adminCreateBtn.disabled = true;
    adminRefreshBtn.disabled = true;
  }
}

function renderList(items) {
  adminList.innerHTML = "";
  if (!items.length) {
    adminList.textContent = "No giveaways.";
    return;
  }

  items.forEach((item) => {
    const wrap = document.createElement("div");
    wrap.className = "list-item";

    const title = document.createElement("div");
    title.className = "list-title";
    title.textContent = `#${item.id} ${item.title}`;

    const meta = document.createElement("div");
    meta.className = "list-meta";
    const status = item.is_active ? "ACTIVE" : "INACTIVE";
    const endsAt = item.ends_at ? ` | Ends: ${item.ends_at}` : "";
    meta.textContent = `Entries: ${item.entry_count} | ${status}${endsAt}`;

    const actions = document.createElement("div");
    actions.className = "actions";

    const btnActivate = document.createElement("button");
    btnActivate.className = "action-btn";
    btnActivate.textContent = "Activate";
    btnActivate.addEventListener("click", () => adminActivate(item.id));

    const btnClose = document.createElement("button");
    btnClose.className = "action-btn";
    btnClose.textContent = "Close";
    btnClose.addEventListener("click", () => adminClose(item.id));

    const btnAnnounce = document.createElement("button");
    btnAnnounce.className = "action-btn";
    btnAnnounce.textContent = "Announce";
    btnAnnounce.addEventListener("click", () => adminAnnounceGiveaway(item.id));

    const btnDraw = document.createElement("button");
    btnDraw.className = "action-btn";
    btnDraw.textContent = "Draw";
    btnDraw.addEventListener("click", () => adminDraw(item.id));

    actions.append(btnActivate, btnClose, btnAnnounce, btnDraw);
    wrap.append(title, meta, actions);
    adminList.appendChild(wrap);
  });
}

async function refreshList() {
  if (!isAdmin) return;
  setAdminStatus("Loading list...");
  try {
    const data = await apiPost("/api/admin/list", {});
    renderList(data);
    setAdminStatus("", "");
  } catch (err) {
    setAdminStatus(err.message || "Failed to load", "error");
  }
}

async function adminCreate() {
  if (!isAdmin) return;
  const title = adminTitle.value.trim();
  const description = adminDescription.value.trim();
  const endsAt = adminEndsAt.value.trim();
  const photoUrl = adminPhotoUrl.value.trim();
  const announce = adminAnnounceToggle.checked;

  if (!title || !description) {
    setCreateStatus("Title and description are required.", "error");
    return;
  }

  setCreateStatus("Creating...");
  try {
    const data = await apiPost("/api/admin/create", {
      title,
      description,
      ends_at: endsAt || null,
      photo_url: photoUrl || null,
      announce,
    });
    setCreateStatus(`Created #${data.giveaway_id}`, "success");
    adminTitle.value = "";
    adminDescription.value = "";
    adminEndsAt.value = "";
    adminPhotoUrl.value = "";
    await refreshList();
  } catch (err) {
    setCreateStatus(err.message || "Create failed", "error");
  }
}

async function adminActivate(id) {
  setAdminStatus("Activating...");
  try {
    const data = await apiPost("/api/admin/activate", { giveaway_id: id });
    if (data.announced) {
      setAdminStatus("Activated + announcement posted", "success");
    } else if (data.announce_error) {
      setAdminStatus(`Activated. Post skipped: ${data.announce_error}`, "info");
    } else {
      setAdminStatus("Activated", "success");
    }
    await refreshList();
  } catch (err) {
    setAdminStatus(err.message || "Activate failed", "error");
  }
}

async function adminClose(id) {
  setAdminStatus("Closing...");
  try {
    await apiPost("/api/admin/close", { giveaway_id: id });
    setAdminStatus("Closed", "success");
    await refreshList();
  } catch (err) {
    setAdminStatus(err.message || "Close failed", "error");
  }
}

async function adminAnnounceGiveaway(id) {
  const photoUrl = window.prompt("Photo URL (optional)") || "";
  setAdminStatus("Announcing...");
  try {
    await apiPost("/api/admin/announce", {
      giveaway_id: id,
      photo_url: photoUrl.trim() || null,
    });
    setAdminStatus("Announcement posted", "success");
  } catch (err) {
    setAdminStatus(err.message || "Announce failed", "error");
  }
}

async function adminDraw(id) {
  setAdminStatus("Drawing winner...");
  try {
    const data = await apiPost("/api/admin/draw", { giveaway_id: id });
    const name = data.username ? `@${data.username}` : data.full_name || data.user_id;
    setAdminStatus(`Winner: ${name}`, "success");
  } catch (err) {
    setAdminStatus(err.message || "Draw failed", "error");
  }
}

joinBtn.addEventListener("click", joinGiveaway);
if (adminCreateBtn) adminCreateBtn.addEventListener("click", adminCreate);
if (adminRefreshBtn) adminRefreshBtn.addEventListener("click", refreshList);

if (tabJoin && tabAdmin) {
  tabJoin.addEventListener("click", () => showTab("join"));
  tabAdmin.addEventListener("click", () => showTab("admin"));
}

loadActive().catch((err) => {
  console.error(err);
  setJoinStatus("Failed to load giveaway.", "error");
});

checkAdmin().then(refreshList).catch(reportError);
