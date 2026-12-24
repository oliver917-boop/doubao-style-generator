const MODES = {
  rewrite: {
    label: "原文",
    placeholder: "例如：会议改到周四下午。",
    hint: "把你想说的观点换成豆包体：开头每次换一种，先说结论，再按原文的层次摊开，并不另加事实。原文有多长，改写就大约多长。原意、数字、否定和不确定说法都留着，不另外作答。",
    generate: "生成豆包体",
    mock: "模拟改写（演示）",
    result: "改写结果",
    empty: "请先输入一句中文。",
    waitLive: "正在调用通义千问。",
    waitMock: "正在生成模拟改写。",
  },
  reply: {
    label: "对方的提问",
    placeholder: "例如：为什么这个项目总是延期？",
    hint: "按豆包回答问题的方式写回复：先宣布直白，先说结论，再按问题的层次掰开。提问有多长，回复就大约多长。最后问要不要精简。",
    generate: "生成豆包体回复",
    mock: "模拟回复（演示）",
    result: "回复",
    empty: "请先输入对方的提问。",
    waitLive: "正在调用通义千问。",
    waitMock: "正在生成模拟回复。",
  },
};

const sourceEl = document.getElementById("source");
const sourceLabel = document.getElementById("source-label");
const modeHint = document.getElementById("mode-hint");
const modeRewriteBtn = document.getElementById("mode-rewrite");
const modeReplyBtn = document.getElementById("mode-reply");
const generateBtn = document.getElementById("generate");
const mockBtn = document.getElementById("mock");
const keyStatusEl = document.getElementById("key-status");
const errorEl = document.getElementById("error");
const waitHintEl = document.getElementById("wait-hint");
const resultPanel = document.getElementById("result-panel");
const resultTitle = document.getElementById("result-title");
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

let mode = "rewrite";
let busy = false;
let waitTimer = null;
let waitStarted = 0;
let lastStatus = null;
let lastResultMeta = "";

function showError(message) {
  errorEl.hidden = !message;
  errorEl.textContent = message || "";
}

function applyMode(next) {
  mode = next === "reply" ? "reply" : "rewrite";
  const spec = MODES[mode];
  modeRewriteBtn.setAttribute("aria-pressed", mode === "rewrite" ? "true" : "false");
  modeReplyBtn.setAttribute("aria-pressed", mode === "reply" ? "true" : "false");
  sourceLabel.textContent = spec.label;
  sourceEl.placeholder = spec.placeholder;
  modeHint.textContent = spec.hint;
  generateBtn.textContent = spec.generate;
  mockBtn.textContent = spec.mock;
  resultTitle.textContent = spec.result;
  resultPanel.hidden = true;
  showError("");
}

function setBusy(next, label) {
  busy = next;
  generateBtn.disabled = next;
  mockBtn.disabled = next;
  modeRewriteBtn.disabled = next;
  modeReplyBtn.disabled = next;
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
      "还没有配置通义千问 API Key。点「生成豆包体」或「生成豆包体回复」不会调用真实模型。可到设置里填写，或设置环境变量 DASHSCOPE_API_KEY。若只想看流程，请用模拟改写或模拟回复。";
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
  if (!data.mock) {
    lastResultMeta = lastResultMeta ? `${lastResultMeta} · 已记入历史` : "已记入历史";
  }
  resultMeta.textContent = lastResultMeta;
  if (!data.mock && !historyDrawer.hidden) {
    loadHistory();
  }
}

async function rewrite(mock) {
  if (busy) return;
  const text = sourceEl.value.trim();
  showError("");
  resultPanel.hidden = true;
  if (!text) {
    showError(MODES[mode].empty);
    return;
  }
  const spec = MODES[mode];
  setBusy(true, mock ? spec.waitMock : spec.waitLive);
  try {
    const { response, data } = await api("/api/rewrite", {
      method: "POST",
      body: JSON.stringify({ text, mock, mode }),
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

const historyDrawer = document.getElementById("history-drawer");
const openHistoryBtn = document.getElementById("open-history");
const closeHistoryBtn = document.getElementById("close-history");
const historyQuery = document.getElementById("history-query");
const historyStatus = document.getElementById("history-status");
const historyList = document.getElementById("history-list");
let historyItems = [];
let historySelected = "";

function formatWhen(iso) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso || "";
  const hh = String(date.getHours()).padStart(2, "0");
  const mm = String(date.getMinutes()).padStart(2, "0");
  return `${date.getMonth() + 1}月${date.getDate()}日 ${hh}:${mm}`;
}

function modeLabel(value) {
  return value === "reply" ? "回复提问" : "改写观点";
}

function renderHistory() {
  const query = historyQuery.value.trim();
  const visible = historyItems.filter((item) => {
    if (!query) return true;
    return `${item.input}\n${item.output}`.includes(query);
  });
  historyList.replaceChildren();
  if (!historyItems.length) {
    historyStatus.textContent = "还没有记录。用通义千问生成之后，输入和回复会出现在这里。";
    return;
  }
  historyStatus.textContent = visible.length ? `共 ${visible.length} 条` : "没有匹配的记录。";
  visible.forEach((item) => {
    const block = document.createElement("article");
    block.className = "history-item";
    const opener = document.createElement("button");
    opener.type = "button";
    opener.className = "history-open";
    const meta = document.createElement("p");
    meta.className = "history-meta";
    meta.textContent = `${modeLabel(item.mode)} · ${formatWhen(item.createdAt)} · ${item.model || ""}`;
    const snippet = document.createElement("p");
    snippet.className = "history-snippet";
    snippet.textContent = item.input || "";
    opener.append(meta, snippet);
    opener.addEventListener("click", () => {
      historySelected = historySelected === item.id ? "" : item.id;
      renderHistory();
    });
    block.append(opener);
    if (historySelected === item.id) {
      const detail = document.createElement("div");
      detail.className = "history-detail";
      const inputTitle = document.createElement("h3");
      inputTitle.textContent = item.mode === "reply" ? "提问" : "原文";
      const inputBody = document.createElement("pre");
      inputBody.textContent = item.input || "";
      const outputTitle = document.createElement("h3");
      outputTitle.textContent = "回复";
      const outputBody = document.createElement("pre");
      outputBody.textContent = item.output || "";
      const actions = document.createElement("div");
      actions.className = "drawer-actions";
      const copyOutput = document.createElement("button");
      copyOutput.type = "button";
      copyOutput.className = "ghost";
      copyOutput.textContent = "复制回复";
      copyOutput.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(item.output || "");
          historyStatus.textContent = "已复制回复。";
        } catch (_err) {
          historyStatus.textContent = "复制失败，请手动选择文本。";
        }
      });
      const restore = document.createElement("button");
      restore.type = "button";
      restore.className = "secondary";
      restore.textContent = "填回输入框";
      restore.addEventListener("click", () => {
        applyMode(item.mode);
        sourceEl.value = item.input || "";
        closeHistory();
        sourceEl.focus();
      });
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "danger";
      remove.textContent = "删除";
      remove.addEventListener("click", () => deleteHistory(item.id));
      actions.append(copyOutput, restore, remove);
      detail.append(inputTitle, inputBody, outputTitle, outputBody, actions);
      block.append(detail);
    }
    historyList.append(block);
  });
}

async function loadHistory() {
  historyStatus.textContent = "正在读取…";
  const { response, data } = await api("/api/history");
  if (!response.ok || !data.ok || !Array.isArray(data.items)) {
    historyStatus.textContent = data.error || "没有读到历史记录。";
    return;
  }
  historyItems = data.items;
  if (historySelected && !historyItems.some((item) => item.id === historySelected)) {
    historySelected = "";
  }
  renderHistory();
}

async function deleteHistory(itemId) {
  if (busy) return;
  const { response, data } = await api(`/api/history/${itemId}`, { method: "DELETE" });
  if (!response.ok || !data.ok) {
    historyStatus.textContent = data.error || "没有删掉。";
    return;
  }
  if (historySelected === itemId) historySelected = "";
  await loadHistory();
}

function openHistory() {
  closeSettings();
  historyDrawer.hidden = false;
  backdrop.hidden = false;
  loadHistory();
}

function closeHistory() {
  historyDrawer.hidden = true;
  if (drawer.hidden) backdrop.hidden = true;
}

function openSettings() {
  closeHistory();
  drawer.hidden = false;
  backdrop.hidden = false;
  apiKeyInput.value = "";
  settingsMsg.textContent = "";
  refreshStatus();
}

function closeSettings() {
  drawer.hidden = true;
  if (historyDrawer.hidden) backdrop.hidden = true;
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
modeRewriteBtn.addEventListener("click", () => {
  if (!busy) applyMode("rewrite");
});
modeReplyBtn.addEventListener("click", () => {
  if (!busy) applyMode("reply");
});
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
openHistoryBtn.addEventListener("click", openHistory);
closeHistoryBtn.addEventListener("click", closeHistory);
historyQuery.addEventListener("input", renderHistory);
backdrop.addEventListener("click", () => {
  closeSettings();
  closeHistory();
});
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

applyMode("rewrite");
refreshStatus();
