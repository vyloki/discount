const apiUrlEl = document.getElementById("apiUrl");
const syncTokenEl = document.getElementById("syncToken");
const autoSyncEl = document.getElementById("autoSync");
const saveBtn = document.getElementById("saveBtn");
const syncBtn = document.getElementById("syncBtn");
const statusBox = document.getElementById("statusBox");

function renderStatus(state) {
  statusBox.className = "status";
  if (state.lastSyncStatus === "ok") {
    statusBox.classList.add("ok");
    const synced = (state.lastSyncedPlatforms || []).join(", ") || "none";
    statusBox.textContent = `Last synced: ${new Date(state.lastSyncAt).toLocaleString()}\nPlatforms: ${synced}`;
  } else if (state.lastSyncStatus === "error" || state.lastSyncStatus === "empty") {
    statusBox.classList.add("error");
    statusBox.textContent = state.lastError || "Sync failed.";
  } else {
    statusBox.textContent = "Configure your Render Sync URL and Token from Settings → Platforms.";
  }
}

async function loadState() {
  const data = await chrome.storage.local.get({
    apiUrl: "",
    syncToken: "",
    autoSync: true,
    lastSyncAt: "",
    lastSyncStatus: "",
    lastSyncedPlatforms: [],
    lastError: "",
  });
  apiUrlEl.value = data.apiUrl;
  syncTokenEl.value = data.syncToken;
  autoSyncEl.checked = Boolean(data.autoSync);
  renderStatus(data);
}

saveBtn.addEventListener("click", async () => {
  await chrome.storage.local.set({
    apiUrl: apiUrlEl.value.trim().replace(/\/+$/, ""),
    syncToken: syncTokenEl.value.trim(),
    autoSync: autoSyncEl.checked,
  });
  statusBox.className = "status ok";
  statusBox.textContent = "Configuration saved.";
});

syncBtn.addEventListener("click", async () => {
  await chrome.storage.local.set({
    apiUrl: apiUrlEl.value.trim().replace(/\/+$/, ""),
    syncToken: syncTokenEl.value.trim(),
    autoSync: autoSyncEl.checked,
  });

  syncBtn.disabled = true;
  syncBtn.textContent = "Syncing...";
  statusBox.className = "status";
  statusBox.textContent = "Uploading cookies to Render...";

  chrome.runtime.sendMessage({ type: "SYNC_ALL" }, async (response) => {
    syncBtn.disabled = false;
    syncBtn.textContent = "Sync All Now";
    if (response?.ok) {
      const synced = (response.result?.synced || []).join(", ") || "none";
      statusBox.className = "status ok";
      statusBox.textContent = `Synced successfully!\nPlatforms: ${synced}`;
    } else {
      statusBox.className = "status error";
      statusBox.textContent = response?.error || "Sync failed.";
    }
  });
});

loadState();
