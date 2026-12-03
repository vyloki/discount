const PLATFORM_DOMAINS = {
  bigbasket: ["bigbasket.com"],
  zepto: ["zepto.com", "zeptonow.com"],
  blinkit: ["blinkit.com"],
  instamart: ["swiggy.com"],
  amazon: ["amazon.in"],
  flipkart_minutes: ["flipkart.com"],
};

const PERIODIC_ALARM_NAME = "dh-periodic-cookie-sync";
let debounceTimer = null;
const pendingPlatforms = new Set();

function matchPlatformForDomain(domain) {
  const clean = String(domain || "").replace(/^\./, "").toLowerCase();
  for (const [platform, suffixes] of Object.entries(PLATFORM_DOMAINS)) {
    for (const suffix of suffixes) {
      if (clean === suffix || clean.endsWith(`.${suffix}`)) {
        return platform;
      }
    }
  }
  return null;
}

async function collectCookiesForPlatform(platform) {
  const suffixes = PLATFORM_DOMAINS[platform] || [];
  const byName = new Map();

  for (const suffix of suffixes) {
    const cookies = await chrome.cookies.getAll({ domain: suffix });
    for (const c of cookies) {
      if (c.name && c.value !== undefined) {
        byName.set(c.name, { name: c.name, value: c.value });
      }
    }
  }

  return Array.from(byName.values());
}

async function getConfig() {
  const data = await chrome.storage.local.get({
    apiUrl: "",
    syncToken: "",
    autoSync: true,
  });
  return {
    apiUrl: String(data.apiUrl || "").trim().replace(/\/+$/, ""),
    syncToken: String(data.syncToken || "").trim(),
    autoSync: Boolean(data.autoSync),
  };
}

async function syncPlatforms(platforms) {
  const config = await getConfig();
  if (!config.apiUrl || !config.syncToken) {
    return {
      ok: false,
      error: "Configure Sync Endpoint URL and Sync Token first.",
    };
  }

  const targetPlatforms =
    platforms && platforms.length > 0 ? platforms : Object.keys(PLATFORM_DOMAINS);

  const sessions = [];
  for (const platform of targetPlatforms) {
    const cookies = await collectCookiesForPlatform(platform);
    if (cookies.length > 0) {
      sessions.push({ platform, cookies });
    }
  }

  if (sessions.length === 0) {
    const msg = "No cookies found in Chrome for the configured platforms.";
    await chrome.storage.local.set({
      lastSyncAt: new Date().toISOString(),
      lastSyncStatus: "empty",
      lastSyncedPlatforms: [],
      lastError: msg,
    });
    return { ok: false, error: msg };
  }

  try {
    const resp = await fetch(config.apiUrl, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Sync-Token": config.syncToken,
      },
      body: JSON.stringify({
        sessions,
        source: "extension",
      }),
    });

    if (!resp.ok) {
      const errText = await resp.text();
      const errMsg = `HTTP ${resp.status}: ${errText.slice(0, 160)}`;
      await chrome.storage.local.set({
        lastSyncAt: new Date().toISOString(),
        lastSyncStatus: "error",
        lastError: errMsg,
      });
      return { ok: false, error: errMsg };
    }

    const result = await resp.json();
    await chrome.storage.local.set({
      lastSyncAt: new Date().toISOString(),
      lastSyncStatus: "ok",
      lastSyncedPlatforms: result.synced || [],
      lastError: "",
    });
    return { ok: true, result };
  } catch (err) {
    const errMsg = String(err?.message || err);
    await chrome.storage.local.set({
      lastSyncAt: new Date().toISOString(),
      lastSyncStatus: "error",
      lastError: errMsg,
    });
    return { ok: false, error: errMsg };
  }
}

chrome.runtime.onInstalled.addListener(() => {
  chrome.alarms.create(PERIODIC_ALARM_NAME, { periodInMinutes: 30 });
});

chrome.runtime.onStartup.addListener(() => {
  chrome.alarms.create(PERIODIC_ALARM_NAME, { periodInMinutes: 30 });
});

chrome.alarms.onAlarm.addListener(async (alarm) => {
  if (alarm.name === PERIODIC_ALARM_NAME) {
    const cfg = await getConfig();
    if (cfg.autoSync && cfg.apiUrl && cfg.syncToken) {
      await syncPlatforms(Object.keys(PLATFORM_DOMAINS));
    }
  }
});

chrome.cookies.onChanged.addListener(async (changeInfo) => {
  if (changeInfo.removed) return;
  const platform = matchPlatformForDomain(changeInfo.cookie?.domain);
  if (!platform) return;

  const cfg = await getConfig();
  if (!cfg.autoSync || !cfg.apiUrl || !cfg.syncToken) return;

  pendingPlatforms.add(platform);
  if (debounceTimer) {
    clearTimeout(debounceTimer);
  }
  debounceTimer = setTimeout(async () => {
    const batch = Array.from(pendingPlatforms);
    pendingPlatforms.clear();
    debounceTimer = null;
    if (batch.length > 0) {
      await syncPlatforms(batch);
    }
  }, 4000);
});

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message?.type === "SYNC_ALL") {
    syncPlatforms(Object.keys(PLATFORM_DOMAINS)).then(sendResponse);
    return true;
  }
  return false;
});
