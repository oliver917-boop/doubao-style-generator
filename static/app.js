const sourceEl = document.getElementById("source");
const generateBtn = document.getElementById("generate");
const mockBtn = document.getElementById("mock");
const keyStatusEl = document.getElementById("key-status");
const errorEl = document.getElementById("error");
const waitHintEl = document.getElementById("wait-hint");
const resultPanel = document.getElementById("result-panel");
const resultText = document.getElementById("result-text");
const resultBadge = document.getElementById("result-badge");
const resultNotice = document.getElementById("result-notice");
const resultMeta = document.getElementById("result-meta");
const copyBtn = document.getElementById("copy");

const openSettingsBtn = document.getElementById("open-settings");
const closeSettingsBtn = document.getElementById("close-settings");
const drawer = document.getElementById("settings-drawer");
const backdrop = document.getElementById("settings-backdrop");
const apiKeyInput = document.getElementById("api-key");
const modelInput = document.getElementById("model");
const keyHintEl = document.getElementById("key-hint");
const saveSettingsBtn = document.getElementById("save-settings");
const testSettingsBtn = document.getElementById("test-settings");
const clearKeyBtn = document.getElementById("clear-key");
const settingsMsg = document.getElementById("settings-msg");

let busy = false;
let waitTimer = null;
let waitStarted = 0;
let lastStatus = null;
let lastResultMeta = "";

function showError(message) {
  errorEl.hidden = !message;
  errorEl.textContent = message || "";
}

function setBusy(next, label) {
  busy = next;
  generateBtn.disabled = next;
  mockBtn.disabled = next;
  saveSettingsBtn.disabled = next;
  testSettingsBtn.disabled = next;
  if (waitTimer) {
    clearInterval(waitTimer);
    waitTimer = null;
  }
  if (!next) {
    waitHintEl.hidden = true;
    waitHintEl.textContent = "";
    return;
  }
  waitStarted = Date.now();
  waitHintEl.hidden = false;
  const tick = () => {
    const seconds = Math.floor((Date.now() - waitStarted) / 1000);
    waitHintEl.textContent = `${label} 已等待 ${seconds} 秒，请不要关闭页面或连续点击。`;
  };
  tick();
  waitTimer = setInterval(tick, 500);
}

async function api(path, options) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  let data = {};
  try {
    data = await response.json();
  } catch (_err) {
    data = { ok: false, error: "本机服务返回了无法解析的内容。" };
  }
  return { response, data };
}

function renderStatus(status) {
  lastStatus = status;
  if (status.hasApiKey) {
    const source = status.keySource === "env" ? "环境变量 DASHSCOPE_API_KEY" : "本机设置";
    keyStatusEl.className = "status ok";
    keyStatusEl.textContent = `已配置通义千问密钥（来自${source}，末尾 ${status.keyHint || "****"}）。当前模型：${status.model}。`;
  } else {
    keyStatusEl.className = "status";
    keyStatusEl.textContent =
      "还没有配置通义千问 API Key。点「生成豆包体」不会调用真实模型。可到设置里填写，或设置环境变量 DASHSCOPE_API_KEY。若只想看流程，请用下方标明的模拟改写。";
  }

  if (status.hasApiKey) {
    keyHintEl.textContent = `当前已有密钥，末尾 ${status.keyHint || "****"}。输入框留空表示不改旧密钥。`;
  } else {
    keyHintEl.textContent = "尚未保存密钥。";
  }
  modelInput.placeholder = `默认 ${status.defaultModel || "qwen-plus"}`;
  if (document.activeElement !== modelInput) {
    modelInput.value = status.storedModel || "";
  }
}

async function refreshStatus() {
  const { data } = await api("/api/health");
  if (data && data.ok) {
    renderStatus(data);
  } else {
    keyStatusEl.className = "status";
    keyStatusEl.textContent = "无法读取本机服务状态。请确认 server.py 已启动。";
  }
}

function showResult(data) {
  resultPanel.hidden = false;
  resultText.textContent = data.rewritten || "";
  if (data.mock) {
    resultBadge.className = "badge mock";
    resultBadge.textContent = "模拟结果";
    resultNotice.hidden = false;
    resultNotice.textContent = data.notice || "这是模拟结果，没有调用通义千问。";
    lastResultMeta = "未调用真实模型";
  } else {
    resultBadge.className = "badge live";
    resultBadge.textContent = "通义千问";
    resultNotice.hidden = true;
    resultNotice.textContent = "";
    lastResultMeta = `${data.providerLabel || "通义千问"} / ${data.model || ""}`;
  }
  resultMeta.textContent = lastResultMeta;
}

async function rewrite(mock) {
  if (busy) return;
  const text = sourceEl.value.trim();
  showError("");
  resultPanel.hidden = true;
  if (!text) {
    showError("请先输入一句中文。");
    return;
  }
  setBusy(true, mock ? "正在生成模拟改写。" : "正在调用通义千问。");
  try {
    const { response, data } = await api("/api/rewrite", {
      method: "POST",
      body: JSON.stringify({ text, mock }),
    });
    if (!response.ok || !data.ok) {
      showError(data.error || "生成失败。");
      return;
    }
    showResult(data);
  } catch (_err) {
    showError("连不上本机服务。请确认应用已经启动。");
  } finally {
    setBusy(false);
  }
}

function openSettings() {
  drawer.hidden = false;
  backdrop.hidden = false;
  apiKeyInput.value = "";
  settingsMsg.textContent = "";
  refreshStatus();
}

function closeSettings() {
  drawer.hidden = true;
  backdrop.hidden = true;
  apiKeyInput.value = "";
}

async function saveSettings(extra) {
  if (busy) return;
  settingsMsg.textContent = "正在保存…";
  const payload = {
    model: modelInput.value.trim(),
    ...extra,
  };
  const typedKey = apiKeyInput.value.trim();
  if (typedKey) payload.apiKey = typedKey;
  const { response, data } = await api("/api/settings", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
  apiKeyInput.value = "";
  if (!response.ok || !data.ok) {
    settingsMsg.textContent = data.error || "保存失败。";
    return;
  }
  renderStatus(data);
  settingsMsg.textContent = "已保存。页面不会回显完整密钥。";
}

generateBtn.addEventListener("click", () => rewrite(false));
mockBtn.addEventListener("click", () => rewrite(true));
copyBtn.addEventListener("click", async () => {
  const text = resultText.textContent || "";
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    resultMeta.textContent = lastResultMeta ? `${lastResultMeta} · 已复制` : "已复制";
  } catch (_err) {
    resultMeta.textContent = lastResultMeta
      ? `${lastResultMeta} · 复制失败，请手动选择文本。`
      : "复制失败，请手动选择文本。";
  }
});

openSettingsBtn.addEventListener("click", openSettings);
closeSettingsBtn.addEventListener("click", closeSettings);
backdrop.addEventListener("click", closeSettings);
saveSettingsBtn.addEventListener("click", () => saveSettings({}));
clearKeyBtn.addEventListener("click", () => saveSettings({ clearKey: true }));
testSettingsBtn.addEventListener("click", async () => {
  if (busy) return;
  settingsMsg.textContent = "正在测试连通…";
  const typedKey = apiKeyInput.value.trim();
  const typedModel = modelInput.value.trim();
  const storedModel = (lastStatus && lastStatus.storedModel) || "";
  if (typedKey || typedModel !== storedModel) {
    await saveSettings({});
  }
  const { response, data } = await api("/api/settings/test", { method: "POST", body: "{}" });
  if (!response.ok || !data.ok) {
    settingsMsg.textContent = data.error || "连通测试失败。";
    return;
  }
  settingsMsg.textContent = `连通成功：${data.reply || "成功"}（${data.model}）`;
});

sourceEl.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
    rewrite(false);
  }
});

refreshStatus();
