const WORKBENCH_THEME_STORAGE_KEY = "wc-theme";
const WORKBENCH_THEMES = new Set(["claude", "host", "deep-blue-tech"]);
const themeButtons = Array.from(document.querySelectorAll("[data-theme-option]"));

function applyWorkbenchTheme(theme) {
  const selectedTheme = WORKBENCH_THEMES.has(theme) ? theme : "claude";
  document.body.dataset.theme = selectedTheme;
  themeButtons.forEach((button) => {
    button.setAttribute("aria-pressed", String(button.dataset.themeOption === selectedTheme));
  });
}

function storedWorkbenchTheme() {
  try {
    return window.localStorage.getItem(WORKBENCH_THEME_STORAGE_KEY) || "claude";
  } catch (_error) {
    return "claude";
  }
}

applyWorkbenchTheme(storedWorkbenchTheme());

themeButtons.forEach((button) => {
  button.addEventListener("click", () => {
    const theme = button.dataset.themeOption || "claude";
    applyWorkbenchTheme(theme);
    try {
      window.localStorage.setItem(WORKBENCH_THEME_STORAGE_KEY, theme);
    } catch (_error) {
      // Theme switching still works for the current page when storage is unavailable.
    }
  });
});

const form = document.querySelector("#generate-form");
const output = document.querySelector("#api-output");
const skillStatusButton = document.querySelector("#skill-status-button");
const skillStatusOutput = document.querySelector("#skill-status-output");
const doctorButton = document.querySelector("#doctor-button");
const doctorOutput = document.querySelector("#doctor-output");
const setupGuideButton = document.querySelector("#setup-guide-button");
const setupGuideOutput = document.querySelector("#setup-guide-output");
const oddsForm = document.querySelector("#odds-form");
const oddsOutput = document.querySelector("#odds-output");
const reportForm = document.querySelector("#report-form");
const reportOutput = document.querySelector("#report-output");
const runForm = document.querySelector("#run-form");
const runResult = document.querySelector("#run-result");
const runsList = document.querySelector("#runs-list");
const queueStats = document.querySelector("#queue-stats");
const failureDashboard = document.querySelector("#failure-dashboard");
const refreshRunsButton = document.querySelector("#refresh-runs-button");
const discoverForm = document.querySelector("#discover-form");
const discoverResult = document.querySelector("#discover-result");
const useSelectedNumsButton = document.querySelector("#use-selected-nums-button");
const runsFilterForm = document.querySelector("#runs-filter-form");
const adminUsageButton = document.querySelector("#admin-usage-button");
const adminUsageOutput = document.querySelector("#admin-usage-output");
const adminUsersButton = document.querySelector("#admin-users-button");
const adminUserCreateForm = document.querySelector("#admin-user-create-form");
const adminUsersOutput = document.querySelector("#admin-users-output");
const consumerDiscoverForm = document.querySelector("#consumer-discover-form");
const consumerDiscoverResult = document.querySelector("#consumer-discover-result");
const consumerRunForm = document.querySelector("#consumer-run-form");
const consumerRunResult = document.querySelector("#consumer-run-result");
const consumerNumsInput = document.querySelector("#consumer-nums");
const consumerSelectedNums = document.querySelector("#consumer-selected-nums");
const demoRunButton = document.querySelector("#demo-run-button");
const oddsImportForm = document.querySelector("#odds-import-form");
const oddsImportResult = document.querySelector("#odds-import-result");
const oddsImportSampleButton = document.querySelector("#odds-import-sample-button");
const demoRunResult = document.querySelector("#demo-run-result");
const ledgerList = document.querySelector("#ledger-list");
const ledgerCalibration = document.querySelector("#ledger-calibration");
const ledgerRefreshButton = document.querySelector("#ledger-refresh-button");
const summaryDataSource = document.querySelector("#summary-data-source");
const summaryRecentReports = document.querySelector("#summary-recent-reports");
const summaryCurrentTask = document.querySelector("#summary-current-task");
const summaryCurrentTaskNote = document.querySelector("#summary-current-task-note");
const stepperSteps = Array.from(document.querySelectorAll(".stepper-step"));
const authTokenInput = document.querySelector("#auth-token");
const authSaveButton = document.querySelector("#auth-save-button");
const authClearButton = document.querySelector("#auth-clear-button");
const authStatus = document.querySelector("#auth-status");
const desktopDataPanel = document.querySelector("#desktop-data-source-panel");
const desktopDataRefreshButton = document.querySelector("#desktop-data-refresh-button");
const desktopDataStatusOutput = document.querySelector("#desktop-data-status-output");
const desktopApiKeyForm = document.querySelector("#desktop-api-key-form");
const desktopApiKeyInput = document.querySelector("#desktop-api-key-input");
const desktopApiKeyDeleteButton = document.querySelector("#desktop-api-key-delete-button");
const desktopApiKeyStatus = document.querySelector("#desktop-api-key-status");
const isDesktopMode = document.body?.dataset?.desktopMode === "true";
const AUTH_TOKEN_STORAGE_KEY = "worldcup-api-token";

function currentAuthToken() {
  return window.localStorage.getItem(AUTH_TOKEN_STORAGE_KEY) || "";
}

function authHeaders(extra = {}) {
  const token = currentAuthToken();
  return token ? { ...extra, "X-API-Token": token } : extra;
}

function updateAuthStatus(message = "") {
  if (!authStatus) {
    return;
  }
  const token = currentAuthToken();
  authStatus.textContent = message || (token ? "已保存 Token，本页请求会按用户隔离 run。" : "未保存 Token；无用户账号时将使用本机兼容模式。");
}

const TERMINAL_STATUSES = new Set(["succeeded", "partial", "partial_no_valid_matches", "failed", "cancelled", "dry_run"]);
const RETRYABLE_STATUSES = new Set(["failed", "partial", "partial_no_valid_matches", "cancelled"]);
const CANCELLABLE_STATUSES = new Set(["queued", "running_fetch", "running_report"]);
const STATUS_STEPS = ["queued", "running_fetch", "running_report", "succeeded"];
const STATUS_LABELS = {
  queued: "排队",
  running_fetch: "获取数据",
  running_report: "生成报告",
  succeeded: "完成",
  partial: "部分完成",
  partial_no_valid_matches: "无有效场次",
  failed: "失败",
  cancelled: "已取消",
  dry_run: "体验完成",
};

function setOnboardingStep(step) {
  const order = ["choose", "generate", "review"];
  const activeIndex = Math.max(0, order.indexOf(step));
  stepperSteps.forEach((item) => {
    const index = order.indexOf(item.dataset.step || "choose");
    item.classList.toggle("is-active", index === activeIndex);
    item.classList.toggle("is-complete", index >= 0 && index < activeIndex);
    if (index === activeIndex) {
      item.setAttribute("aria-current", "step");
    } else {
      item.removeAttribute("aria-current");
    }
  });
}

function updateCurrentTaskSummary(status = "idle", note = "准备好开始新的推演") {
  if (!summaryCurrentTask) {
    return;
  }
  summaryCurrentTask.textContent = status === "idle" ? "无任务" : (STATUS_LABELS[status] || status);
  if (summaryCurrentTaskNote) {
    summaryCurrentTaskNote.textContent = note;
  }
}

function summarizeRunsForWorkbench(runs) {
  if (summaryRecentReports) {
    const completed = runs.filter((run) => ["succeeded", "partial", "dry_run"].includes(run.status)).length;
    summaryRecentReports.textContent = completed ? `已完成 ${completed} 份` : "还没有报告";
  }
  const active = runs.find((run) => !TERMINAL_STATUSES.has(run.status));
  if (active) {
    updateCurrentTaskSummary(active.status, `${(active.nums || []).join(" ") || active.title || "报告"} 正在处理`);
    setOnboardingStep(active.status === "queued" || active.status === "running_fetch" ? "generate" : "review");
    return;
  }
  if (runs.some((run) => ["succeeded", "partial", "dry_run"].includes(run.status))) {
    updateCurrentTaskSummary("idle", "最近报告可查看或导出");
    setOnboardingStep("review");
  } else {
    updateCurrentTaskSummary("idle", "准备好开始新的推演");
    setOnboardingStep("choose");
  }
}

async function postJson(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(body),
  });
  const payload = await response.json();
  if (!response.ok) {
    payload.http_error = true;
    payload.status_code = response.status;
  }
  return payload;
}

async function getJson(url) {
  const response = await fetch(url, { headers: authHeaders() });
  const payload = await response.json();
  if (!response.ok) {
    payload.http_error = true;
    payload.status_code = response.status;
  }
  return payload;
}

function writeJson(node, payload) {
  if (node) {
    node.textContent = JSON.stringify(payload, null, 2);
  }
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function renderHealth(health) {
  if (!health) {
    return '<span class="muted">health: 未记录</span>';
  }
  const validCount = Number(health.valid_count ?? 0);
  const invalidCount = Number(health.invalid_count ?? 0);
  const summary = escapeHtml(health.summary || `有效 ${validCount} / 不可用 ${invalidCount}`);
  return `<span class="health-pill" title="${summary}">有效 ${validCount} · 不可用 ${invalidCount}</span>`;
}

async function fetchReportBlobUrl(reportUrl) {
  // Report routes require X-API-Token; a plain link/iframe cannot send it,
  // so fetch with the saved token and hand the browser a blob URL.
  const response = await fetch(reportUrl, { headers: authHeaders() });
  if (!response.ok) {
    throw new Error(`报告读取失败（${response.status}），请确认顶部 Token 已保存。`);
  }
  return URL.createObjectURL(await response.blob());
}

async function openAuthedReport(reportUrl) {
  const win = window.open("", "_blank");
  try {
    const blobUrl = await fetchReportBlobUrl(reportUrl);
    if (win) {
      win.location.href = blobUrl;
    } else {
      window.location.href = blobUrl;
    }
  } catch (error) {
    if (win) win.close();
    window.alert(error.message);
  }
}

function openReportButton(reportUrl, label = "打开报告") {
  if (!reportUrl) {
    return "";
  }
  return `<button type="button" class="secondary-button open-report-button" data-report-url="${escapeHtml(reportUrl)}">${label}</button>`;
}

function previewButton(reportUrl, runId) {
  if (!reportUrl) {
    return "";
  }
  return `<button type="button" class="secondary-button preview-report-button" data-report-url="${reportUrl}" data-run-id="${runId}">预览报告</button>`;
}

function exportLink(runId) {
  const href = `/api/runs/${encodeURIComponent(runId)}/export.zip`;
  return `<a class="secondary-link" href="${href}">导出 ZIP</a>`;
}

function predictionLink(run) {
  if (!run?.artifacts?.prediction_exists && !run?.prediction_exists) {
    return "";
  }
  const runId = encodeURIComponent(run.run_id);
  return `<a class="secondary-link" href="/api/runs/${runId}/prediction" target="_blank" rel="noreferrer">prediction.json</a>`;
}

function renderDataQuality(dataQuality) {
  if (!dataQuality) {
    return '<span class="muted">质量: 未生成</span>';
  }
  const grade = escapeHtml(dataQuality.grade || "?");
  const status = escapeHtml(dataQuality.status || "unknown");
  const score = dataQuality.score === undefined ? "" : ` · ${Number(dataQuality.score)}`;
  const summary = escapeHtml(dataQuality.summary || `${grade} ${status}`);
  return `<span class="quality-pill quality-${grade.toLowerCase()}" title="${summary}">质量 ${grade} · ${status}${score}</span>`;
}

function formatFriendlyDate(value) {
  if (!value) {
    return "";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "";
  }
  return date.toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function renderBeginnerRunTitle(run) {
  return escapeHtml(run.title || "赛前数据研究报告");
}

function renderBeginnerRunMeta(run) {
  const nums = (run.nums || []).join(" ");
  const statusLabel = STATUS_LABELS[run.status] || "状态待确认";
  const updatedAt = formatFriendlyDate(run.updated_at);
  const createdAt = formatFriendlyDate(run.created_at);
  const timestamp = updatedAt || createdAt;
  const timestampLabel = timestamp ? ` · ${updatedAt ? "更新" : "创建"} ${timestamp}` : "";
  return escapeHtml(`比赛编号 ${nums || "未记录"} · ${statusLabel}${timestampLabel}`);
}


function renderDataTrust(trust) {
  if (!trust) {
    return '<div class="trust-panel muted">数据可信度：生成报告后显示。</div>';
  }
  const missing = (trust.missing_markets || []).length
    ? `<p>缺失盘口：${escapeHtml((trust.missing_markets || []).join("、"))}</p>`
    : "";
  const limitations = (trust.limitations || []).map((item) => `<li>${escapeHtml(item)}</li>`).join("");
  return `
    <div class="trust-panel">
      <strong>数据可信度 ${escapeHtml(trust.grade || "?")} · ${escapeHtml(trust.trust_level || "未知")}</strong>
      <p>${escapeHtml(trust.plain_language || trust.summary || "")}</p>
      <p>来源：${escapeHtml(trust.source_label || "未知")}</p>
      ${missing}
      ${limitations ? `<ul>${limitations}</ul>` : ""}
    </div>
  `;
}

function runActionButtons(run) {
  const runId = escapeHtml(run.run_id);
  const retry = RETRYABLE_STATUSES.has(run.status)
    ? `<button type="button" class="secondary-button retry-run-button" data-run-id="${runId}">重试</button>`
    : "";
  const cancel = CANCELLABLE_STATUSES.has(run.status)
    ? `<button type="button" class="danger-button cancel-run-button" data-run-id="${runId}">取消</button>`
    : "";
  return retry || cancel ? `<div class="run-controls">${retry}${cancel}</div>` : "";
}

function progressPercent(status) {
  if (status === "queued") {
    return 12;
  }
  if (status === "running_fetch") {
    return 42;
  }
  if (status === "running_report") {
    return 72;
  }
  if (status === "succeeded") {
    return 100;
  }
  if (status === "partial" || status === "partial_no_valid_matches" || status === "failed" || status === "cancelled") {
    return 100;
  }
  return 0;
}

function renderProgress(run) {
  const status = run.status;
  const currentIndex = STATUS_STEPS.indexOf(status);
  const terminal = TERMINAL_STATUSES.has(status);
  const steps = STATUS_STEPS.map((step, index) => {
    const complete = status === "succeeded" || (currentIndex >= 0 && index <= currentIndex);
    const active = step === status;
    return `<span class="${complete ? "complete" : ""} ${active ? "active" : ""}">${STATUS_LABELS[step]}</span>`;
  }).join("");
  const terminalLabel = terminal && !STATUS_STEPS.includes(status)
    ? `<span class="terminal ${status}">${STATUS_LABELS[status] || status}</span>`
    : "";
  return `
    <div class="run-progress" aria-label="run progress">
      <div class="progress-track"><div class="progress-fill" style="width: ${progressPercent(status)}%"></div></div>
      <div class="progress-steps">${steps}${terminalLabel}</div>
    </div>
  `;
}

function renderRunResult(run) {
  if (!runResult) {
    return;
  }
  if (run.http_error || !run.run_id) {
    runResult.innerHTML = `<span class="muted">请求未完成：${escapeHtml(run.detail || "unknown error")}</span>`;
    return;
  }
  const runId = escapeHtml(run.run_id);
  const reportUrl = escapeHtml(run.report_url || run.artifacts?.report_url || "");
  const health = run.odds_health;
  const healthSummary = escapeHtml(health?.summary || "");
  const reportLink = reportUrl ? openReportButton(reportUrl) : "<span>暂无报告</span>";
  runResult.innerHTML = `
    <strong>${renderBeginnerRunTitle(run)}</strong>
    <span>${renderBeginnerRunMeta(run)}</span>
    ${renderHealth(health)}
    ${renderDataQuality(run.data_quality)}
    ${renderDataTrust(run.data_trust)}
    ${healthSummary ? `<span class="health-summary">${healthSummary}</span>` : ""}
    ${renderProgress(run)}
    ${reportLink}
    ${exportLink(run.run_id)}
    ${predictionLink(run)}
    ${previewButton(reportUrl, runId)}
    ${runActionButtons(run)}
    <div class="report-preview" id="report-preview-${runId}" hidden></div>
  `;
}

function renderImportHistory(imports) {
  if (!imports?.length) {
    return "";
  }
  const rows = imports
    .map((item) => {
      const importId = escapeHtml(item.import_id);
      const validNums = (item.health?.valid_nums || []).join(" ");
      const origin = item.data_origin === "demo_sample" ? "Demo 样例（合成数据）" : "用户导入";
      return `
        <article class="run-row import-history-row">
          <div>
            <strong>${escapeHtml(item.title || "用户导入数据报告")}</strong>
            <p>${origin} · 编号 ${escapeHtml(validNums || "未记录")} · 导入 ${escapeHtml(formatFriendlyDate(item.imported_at))}</p>
            <p>${renderHealth(item.health)}</p>
          </div>
          <div class="run-links">${openReportButton(item.report_url)}${previewButton(item.report_url, importId)}</div>
          <div class="report-preview" id="report-preview-${importId}" hidden></div>
        </article>
      `;
    })
    .join("");
  return `<h3 class="history-subheading">导入报告</h3>${rows}`;
}

function renderRuns(runs, imports = []) {
  if (!runsList) {
    return;
  }
  if (!runs.length && !imports.length) {
    runsList.innerHTML = '<p class="muted empty-reports">从左侧生成第一份报告，或在下方导入数据。</p>';
    return;
  }
  runsList.innerHTML = renderImportHistory(imports) + (runs.length ? '<h3 class="history-subheading">任务报告</h3>' : "") + runs
    .map((run) => {
      const runId = escapeHtml(run.run_id);
      const reportUrl = escapeHtml(run.report_url || "");
      const report = reportUrl
        ? `${openReportButton(reportUrl)}${previewButton(reportUrl, runId)}`
        : '<span class="muted">无报告</span>';
      return `
        <article class="run-row">
          <div>
            <strong>${renderBeginnerRunTitle(run)}</strong>
            <p>${renderBeginnerRunMeta(run)}</p>
            <p>${renderHealth(run.odds_health)} ${renderDataQuality(run.data_quality)}</p>
          </div>
          <div class="run-links">${report}${exportLink(run.run_id)}${predictionLink(run)}</div>
          ${runActionButtons(run)}
          <div class="report-preview" id="report-preview-${runId}" hidden></div>
        </article>
      `;
    })
    .join("");
}

function renderQueueStats(stats) {
  if (!queueStats) {
    return;
  }
  if (stats.http_error) {
    queueStats.innerHTML = `<span class="muted">队列状态读取失败：${escapeHtml(stats.detail || "unknown error")}</span>`;
    return;
  }
  queueStats.innerHTML = `
    <span>排队 ${Number(stats.queued_count || 0)}</span>
    <span>运行 ${Number(stats.active_count || 0)}</span>
    <span>并发上限 ${Number(stats.max_concurrent_runs || 1)}</span>
  `;
}

function renderFailureDashboard(payload) {
  if (!failureDashboard) {
    return;
  }
  if (payload.http_error) {
    failureDashboard.innerHTML = `<span class="muted">失败概览读取失败：${escapeHtml(payload.detail || "unknown error")}</span>`;
    return;
  }
  const counts = Object.entries(payload.counts || {});
  const countPills = counts.length
    ? counts.map(([category, count]) => `<span>${escapeHtml(category)} ${Number(count || 0)}</span>`).join("")
    : '<span class="muted">暂无失败记录</span>';
  const recent = (payload.recent || []).slice(0, 5);
  const recentRows = recent.length
    ? recent.map((item) => `
        <li>
          <strong>${escapeHtml(item.category)}</strong>
          <span>${escapeHtml(item.title || item.run_id)} · ${escapeHtml(item.status)} · ${escapeHtml((item.nums || []).join(" "))}</span>
          ${item.summary ? `<small>${escapeHtml(item.summary)}</small>` : ""}
        </li>
      `).join("")
    : "";
  failureDashboard.innerHTML = `
    <div class="failure-counts">${countPills}</div>
    ${recentRows ? `<ul>${recentRows}</ul>` : ""}
  `;
}

function renderAdminUsers(payload, oneTimeToken = "") {
  if (!adminUsersOutput) {
    return;
  }
  if (payload.http_error) {
    adminUsersOutput.innerHTML = `<p class="muted">用户管理读取失败：${escapeHtml(payload.detail || "unknown error")}</p>`;
    return;
  }
  const users = payload.users || (payload.user ? [payload.user] : []);
  const tokenNotice = oneTimeToken
    ? `<p class="token-once"><strong>一次性 Token：</strong><code>${escapeHtml(oneTimeToken)}</code></p>`
    : "";
  const rows = users.length
    ? users.map((user) => {
        const quota = user.quota || {};
        const active = Number(user.active) === 1 || user.active === true;
        return `
          <tr>
            <td>${escapeHtml(user.username)}</td>
            <td>${escapeHtml(user.role)}</td>
            <td>${escapeHtml(user.plan)}</td>
            <td>${Number(quota.run_quota ?? user.run_quota ?? 0)}</td>
            <td>${Number(quota.real_runs_used ?? 0)}</td>
            <td>${Number(quota.remaining_real_runs ?? 0)}</td>
            <td>${active ? "active" : "disabled"}</td>
            <td><code>${escapeHtml(user.token_preview || "")}</code></td>
          </tr>
        `;
      }).join("")
    : '<tr><td colspan="8">暂无用户</td></tr>';
  adminUsersOutput.innerHTML = `
    ${tokenNotice}
    <table class="admin-users-table">
      <thead><tr><th>用户</th><th>角色</th><th>Plan</th><th>Quota</th><th>Used</th><th>Remaining</th><th>Status</th><th>Token</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>
  `;
}

async function refreshAdminUsers() {
  if (!adminUsersOutput) {
    return;
  }
  adminUsersOutput.textContent = "读取中...";
  renderAdminUsers(await getJson("/api/admin/users"));
}

function renderSetupGuide(payload) {
  if (!setupGuideOutput) {
    return;
  }
  if (payload.http_error) {
    setupGuideOutput.innerHTML = `<p class="muted">启动指南读取失败：${escapeHtml(payload.detail || "unknown error")}</p>`;
    return;
  }
  const steps = (payload.steps || []).map((step) => `<li>${escapeHtml(step)}</li>`).join("");
  const commands = (payload.commands || []).map((command) => `<code>${escapeHtml(command)}</code>`).join("");
  setupGuideOutput.innerHTML = `
    <div class="setup-guide-summary">
      <strong>${escapeHtml(payload.status || "unknown")}</strong>
      <span>${escapeHtml((payload.missing || []).length)} missing item(s)</span>
    </div>
    ${steps ? `<ol>${steps}</ol>` : ""}
    ${commands ? `<div class="setup-guide-commands">${commands}</div>` : ""}
    <pre>${escapeHtml(JSON.stringify(payload.config || {}, null, 2))}</pre>
  `;
}

function renderDesktopKeyStatus(keyState) {
  if (!desktopApiKeyStatus) {
    return;
  }
  if (!keyState) {
    desktopApiKeyStatus.textContent = "Key 状态未知。";
    return;
  }
  desktopApiKeyStatus.textContent = "the_odds_api 入口已停用，不收集 API Key；如曾保存可删除本机存量。";
}

function renderDesktopDataStatus(payload) {
  if (!desktopDataStatusOutput) {
    return;
  }
  if (payload.http_error) {
    if (payload.status_code === 404 && desktopDataPanel) {
      desktopDataPanel.hidden = true;
      return;
    }
    desktopDataStatusOutput.innerHTML = `<p class="muted">桌面数据来源状态不可用：${escapeHtml(payload.detail || "unknown error")}</p>`;
    return;
  }
  if (desktopDataPanel) {
    desktopDataPanel.hidden = false;
  }
  const sources = payload.sources || {};
  const local = sources.local_fallback || {};
  const publicSource = sources.public_source || {};
  const keyState = sources.user_key || {};
  renderDesktopKeyStatus(keyState);
  desktopDataStatusOutput.innerHTML = `
    <div class="desktop-source-grid">
      <article>
        <strong>本地 fallback</strong>
        <p>${local.available ? "可用" : "不可用"} · ${escapeHtml(local.source || "local/demo/offline")} · ${local.realtime ? "实时" : "非实时"}</p>
        <small>${escapeHtml(local.reason || "")}</small>
      </article>
      <article>
        <strong>公开数据源</strong>
        <p>${escapeHtml(publicSource.status || "not_checked")} · ${publicSource.available ? "可用" : "不可用"} · ${publicSource.realtime ? "实时" : "非实时"}</p>
        <small>${escapeHtml(publicSource.reason || "仅在显式检查/抓取成功后更新；不会隐式联网。")}</small>
      </article>
      <article>
        <strong>用户 Key</strong>
        <p>${keyState.configured ? "已配置" : "未配置"} ${keyState.masked ? `· ${escapeHtml(keyState.masked)}` : ""}</p>
        <small>${escapeHtml(keyState.storage || "local user configuration")}</small>
      </article>
    </div>
    <p class="desktop-updated">更新时间：${escapeHtml(payload.updated_at || "未知")}</p>
    ${payload.degraded ? `<p class="desktop-degraded">降级原因：${escapeHtml(payload.reason || "unknown")}</p>` : ""}
    <p class="desktop-compliance">${escapeHtml(payload.compliance_notice || "")}</p>
  `;
}

async function refreshDesktopDataStatus() {
  if (!desktopDataStatusOutput) {
    return;
  }
  desktopDataStatusOutput.textContent = "读取中...";
  renderDesktopDataStatus(await getJson("/api/desktop/data-status"));
}

async function saveDesktopApiKey(apiKey) {
  const response = await fetch("/api/desktop/settings/api-keys/the_odds_api", {
    method: "PUT",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ api_key: apiKey }),
  });
  const payload = await response.json();
  if (!response.ok) {
    payload.http_error = true;
    payload.status_code = response.status;
  }
  return payload;
}

async function deleteDesktopApiKey() {
  const response = await fetch("/api/desktop/settings/api-keys/the_odds_api", {
    method: "DELETE",
    headers: authHeaders(),
  });
  const payload = await response.json();
  if (!response.ok) {
    payload.http_error = true;
    payload.status_code = response.status;
  }
  return payload;
}

if (desktopDataRefreshButton) {
  desktopDataRefreshButton.addEventListener("click", refreshDesktopDataStatus);
}

if (desktopApiKeyForm && desktopApiKeyInput) {
  desktopApiKeyForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const apiKey = desktopApiKeyInput.value;
    if (!apiKey.trim()) {
      if (desktopApiKeyStatus) desktopApiKeyStatus.textContent = "请输入非空 API Key。";
      return;
    }
    if (desktopApiKeyStatus) desktopApiKeyStatus.textContent = "保存中...";
    const payload = await saveDesktopApiKey(apiKey);
    desktopApiKeyInput.value = "";
    if (payload.http_error) {
      if (desktopApiKeyStatus) desktopApiKeyStatus.textContent = `保存失败：${payload.detail || "unknown error"}`;
      return;
    }
    renderDesktopKeyStatus(payload);
    await refreshDesktopDataStatus();
  });
}

if (desktopApiKeyDeleteButton) {
  desktopApiKeyDeleteButton.addEventListener("click", async () => {
    if (desktopApiKeyStatus) desktopApiKeyStatus.textContent = "删除中...";
    const payload = await deleteDesktopApiKey();
    if (payload.http_error) {
      if (desktopApiKeyStatus) desktopApiKeyStatus.textContent = `删除失败：${payload.detail || "unknown error"}`;
      return;
    }
    renderDesktopKeyStatus(payload);
    await refreshDesktopDataStatus();
  });
}

if (authTokenInput) {
  authTokenInput.value = currentAuthToken();
  updateAuthStatus();
}

if (authSaveButton && authTokenInput) {
  authSaveButton.addEventListener("click", async () => {
    const token = authTokenInput.value.trim();
    if (token) {
      window.localStorage.setItem(AUTH_TOKEN_STORAGE_KEY, token);
    } else {
      window.localStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
    }
    const me = await getJson("/api/me");
    updateAuthStatus(me.http_error ? `Token 已保存，但验证失败：${me.detail || "unknown error"}` : `已登录：${me.user?.username || "system"}（${me.user?.role || "unknown"}）`);
    await refreshRuns();
    await refreshLedger();
  });
}

if (authClearButton && authTokenInput) {
  authClearButton.addEventListener("click", async () => {
    window.localStorage.removeItem(AUTH_TOKEN_STORAGE_KEY);
    authTokenInput.value = "";
    updateAuthStatus("已清除本机保存的 Token。");
    await refreshRuns();
    await refreshLedger();
  });
}

document.addEventListener("click", (event) => {
  const openButton = event.target.closest(".open-report-button");
  if (openButton?.dataset.reportUrl) {
    openAuthedReport(openButton.dataset.reportUrl);
  }
});

document.addEventListener("click", async (event) => {
  const button = event.target.closest(".preview-report-button");
  if (!button) {
    return;
  }
  const reportUrl = button.dataset.reportUrl;
  const runId = button.dataset.runId;
  const preview = document.querySelector(`#report-preview-${CSS.escape(runId)}`);
  if (!preview || !reportUrl) {
    return;
  }
  const isHidden = preview.hasAttribute("hidden");
  if (isHidden) {
    button.disabled = true;
    try {
      const blobUrl = await fetchReportBlobUrl(reportUrl);
      preview.innerHTML = `<iframe title="报告预览 ${escapeHtml(runId)}" src="${blobUrl}"></iframe>`;
      preview.removeAttribute("hidden");
      button.textContent = "收起预览";
    } catch (error) {
      preview.innerHTML = `<p class="muted">${escapeHtml(error.message)}</p>`;
      preview.removeAttribute("hidden");
    } finally {
      button.disabled = false;
    }
  } else {
    preview.setAttribute("hidden", "");
    button.textContent = "预览报告";
  }
});

document.addEventListener("click", async (event) => {
  const retryButton = event.target.closest(".retry-run-button");
  const cancelButton = event.target.closest(".cancel-run-button");
  if (!retryButton && !cancelButton) {
    return;
  }
  const button = retryButton || cancelButton;
  const runId = button.dataset.runId;
  if (!runId) {
    return;
  }
  button.disabled = true;
  const action = retryButton ? "retry" : "cancel";
  const payload = await postJson(`/api/runs/${encodeURIComponent(runId)}/${action}`, {});
  renderRunResult(payload);
  await refreshRuns();
  if (action === "retry" && payload.run_id && !TERMINAL_STATUSES.has(payload.status)) {
    pollRun(payload.run_id);
  }
});

async function refreshRuns() {
  if (!runsList) {
    return;
  }
  runsList.textContent = "读取中...";
  const params = new URLSearchParams();
  if (runsFilterForm) {
    const data = new FormData(runsFilterForm);
    for (const key of ["status", "num", "quality", "q"]) {
      const value = String(data.get(key) || "").trim();
      if (value) params.set(key, value);
    }
  }
  const runsUrl = `/api/runs${params.toString() ? `?${params.toString()}` : ""}`;
  const [payload, stats, failures, importsPayload] = await Promise.all([
    getJson(runsUrl),
    getJson("/api/runs/queue"),
    getJson("/api/runs/failures"),
    getJson("/api/imports"),
  ]);
  renderRuns(payload.runs || [], importsPayload.imports || []);
  summarizeRunsForWorkbench(payload.runs || []);
  renderQueueStats(stats);
  renderFailureDashboard(failures);
}

async function pollRun(runId) {
  const detail = await getJson(`/api/runs/${encodeURIComponent(runId)}`);
  renderRunResult(detail);
  if (detail.http_error) {
    return;
  }
  await refreshRuns();
  if (!TERMINAL_STATUSES.has(detail.status)) {
    window.setTimeout(() => pollRun(runId), 1000);
  }
}


function selectedConsumerNums() {
  if (consumerDiscoverResult) {
    const checkboxes = Array.from(consumerDiscoverResult.querySelectorAll('input[type="checkbox"]'));
    if (checkboxes.length) {
      return checkboxes.filter((item) => item.checked).map((item) => item.value).join(" ");
    }
  }
  return consumerNumsInput ? consumerNumsInput.value : "";
}

function updateConsumerSelectedNums() {
  if (!consumerSelectedNums) {
    return;
  }
  const nums = selectedConsumerNums();
  consumerSelectedNums.textContent = nums ? `将生成：${nums}` : "暂无可生成编号。";
}

function renderConsumerDiscover(payload) {
  if (!consumerDiscoverResult) {
    return;
  }
  if (payload.http_error) {
    consumerDiscoverResult.innerHTML = `<p class="muted">检查失败：${escapeHtml(payload.detail || "unknown error")}</p>`;
    updateCurrentTaskSummary("idle", "检查未完成，请稍后重试");
    return;
  }
  const validNums = payload.valid_nums || [];
  const invalidEntries = Object.entries(payload.invalid || {});
  const validList = validNums.length
    ? validNums.map((num) => `
        <label class="check-row">
          <input type="checkbox" value="${escapeHtml(num)}" checked>
          <span>${escapeHtml(num)}</span>
        </label>
      `).join("")
    : '<p class="muted">暂未发现可用场次，请检查编号或稍后重试。</p>';
  const invalidList = invalidEntries.length
    ? `<ul>${invalidEntries.map(([num, reason]) => `<li><strong>${escapeHtml(num)}</strong>：${escapeHtml(reason)}</li>`).join("")}</ul>`
    : '<p class="muted">没有不可用编号。</p>';
  consumerDiscoverResult.innerHTML = `
    <p>${escapeHtml(payload.summary || "检查完成")}</p>
    <div class="consumer-num-grid">
      <div><h4>可用于生成</h4>${validList}</div>
      <div><h4>暂不可用</h4>${invalidList}</div>
    </div>
  `;
  updateConsumerSelectedNums();
  updateCurrentTaskSummary("idle", validNums.length ? "可用场次已选好" : "没有发现可用场次");
  if (validNums.length) {
    setOnboardingStep("generate");
  }
}

function renderConsumerRun(run) {
  if (!consumerRunResult) {
    return;
  }
  if (run.http_error || !run.run_id) {
    consumerRunResult.innerHTML = `<p class="muted">生成失败：${escapeHtml(run.detail || "unknown error")}</p>`;
    updateCurrentTaskSummary("failed", "请检查编号或稍后重试");
    return;
  }
  const runId = escapeHtml(run.run_id);
  const reportUrl = escapeHtml(run.report_url || run.artifacts?.report_url || "");
  const reportLink = reportUrl
    ? openReportButton(reportUrl)
    : '<span class="muted">报告生成中或暂无报告</span>';
  consumerRunResult.innerHTML = `
    <div class="consumer-status-card">
      <strong>${renderBeginnerRunTitle(run)}</strong>
      <span>${renderBeginnerRunMeta(run)}</span>
      ${renderHealth(run.odds_health)}
      ${renderDataQuality(run.data_quality)}
      ${renderDataTrust(run.data_trust)}
      ${renderProgress(run)}
      <div class="run-links">${reportLink}${exportLink(run.run_id)}${predictionLink(run)}${previewButton(reportUrl, `consumer-${runId}`)}</div>
      <div class="report-preview" id="report-preview-consumer-${runId}" hidden></div>
    </div>
  `;
  updateCurrentTaskSummary(run.status, TERMINAL_STATUSES.has(run.status) ? "报告已可查看或导出" : "任务正在处理");
  setOnboardingStep(TERMINAL_STATUSES.has(run.status) ? "review" : "generate");
}

async function pollConsumerRun(runId) {
  const detail = await getJson(`/api/runs/${encodeURIComponent(runId)}`);
  renderConsumerRun(detail);
  await refreshRuns();
  if (!detail.http_error && !TERMINAL_STATUSES.has(detail.status)) {
    window.setTimeout(() => pollConsumerRun(runId), 1000);
  }
}

if (consumerDiscoverForm && consumerDiscoverResult) {
  consumerDiscoverForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(consumerDiscoverForm);
    const timeoutValue = Number(data.get("timeout") || 60);
    consumerDiscoverResult.textContent = "自动抓取已停用（无数据授权记录）。请使用体验模式，或在下方「导入赛事数据」中导入自备数据。";
    updateCurrentTaskSummary("idle", "抓取已停用，请导入自备数据");
    setOnboardingStep("choose");
  });

  consumerDiscoverResult.addEventListener("change", (event) => {
    if (event.target.matches('input[type="checkbox"]')) {
      updateConsumerSelectedNums();
    }
  });
}

async function runDemoReport(target) {
  if (target) {
    target.textContent = "正在用合成样例生成报告...";
  }
  updateCurrentTaskSummary("running_report", "正在生成 Demo 样例报告");
  setOnboardingStep("generate");
  const payload = await postJson("/api/demo/report", {});
  if (payload.http_error) {
    if (target) {
      target.innerHTML = `<p class="muted">Demo 生成失败（${payload.status_code}）：${escapeHtml(payload.detail || "unknown error")}。请先在页面顶部保存 Token。</p>`;
    }
    updateCurrentTaskSummary("failed", "Demo 未生成，请检查 Token");
    return;
  }
  const health = payload.health || {};
  if (target) {
    target.innerHTML = `
      <div class="consumer-status-card">
        <strong>${escapeHtml(payload.title || "Demo 样例报告")}</strong>
        <span>合成数据 · 有效编号 ${(health.valid_nums || []).map(escapeHtml).join("、")} · ${escapeHtml(health.summary || "")}</span>
        <div class="run-links">${openReportButton(payload.report_url, "打开 Demo 报告")}${previewButton(payload.report_url, payload.import_id)}</div>
        <div class="report-preview" id="report-preview-${escapeHtml(payload.import_id)}" hidden></div>
      </div>
    `;
  }
  updateCurrentTaskSummary("idle", "Demo 样例报告已生成，可打开查看");
  setOnboardingStep("review");
  await refreshRuns();
}

if (demoRunButton) {
  demoRunButton.addEventListener("click", () => runDemoReport(demoRunResult));
}

if (consumerRunForm && consumerRunResult) {
  consumerRunForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(consumerRunForm);
    const timeoutValue = Number(data.get("timeout") || 60);
    const nums = selectedConsumerNums();
    const trialMode = data.get("trial_mode") === "on";
    if (trialMode) {
      // Trial mode generates a real sample report via the import pipeline,
      // not an empty dry-run record.
      await runDemoReport(consumerRunResult);
      return;
    }
    consumerRunResult.textContent = "已提交任务，正在排队生成...";
    updateCurrentTaskSummary(trialMode ? "dry_run" : "queued", trialMode ? "正在准备示例报告" : "任务已提交");
    setOnboardingStep("generate");
    const payload = await postJson("/api/runs", {
      nums,
      title: data.get("title"),
      theme: data.get("theme"),
      timeout: Number.isFinite(timeoutValue) ? timeoutValue : 60,
      dry_run: trialMode,
      background: !trialMode,
    });
    renderConsumerRun(payload);
    await refreshRuns();
    if (payload.run_id && !TERMINAL_STATUSES.has(payload.status)) {
      pollConsumerRun(payload.run_id);
    }
  });
}

if (form && output) {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(form);
    output.textContent = "生成中...";

    const payload = await postJson("/api/generate", {
      match_id: data.get("match_id"),
      theme: data.get("theme"),
    });

    writeJson(output, payload);
  });
}

if (skillStatusButton && skillStatusOutput) {
  skillStatusButton.addEventListener("click", async () => {
    skillStatusOutput.textContent = "读取中...";
    const response = await fetch("/api/skill/status", { headers: authHeaders() });
    writeJson(skillStatusOutput, await response.json());
  });
}

if (doctorButton && doctorOutput) {
  doctorButton.addEventListener("click", async () => {
    doctorOutput.textContent = "体检中...";
    writeJson(doctorOutput, await getJson("/api/system/doctor"));
  });
}

if (setupGuideButton && setupGuideOutput) {
  setupGuideButton.addEventListener("click", async () => {
    setupGuideOutput.textContent = "读取中...";
    renderSetupGuide(await getJson("/api/system/setup-guide"));
  });
}

if (oddsForm && oddsOutput) {
  oddsForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(oddsForm);
    oddsOutput.textContent = "读取停用说明...";

    const payload = await postJson("/api/odds/fetch", {
      nums: data.get("nums"),
      out_path: data.get("out_path"),
      dry_run: true,
    });

    writeJson(oddsOutput, payload);
  });
}

if (reportForm && reportOutput) {
  reportForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(reportForm);
    reportOutput.textContent = "生成中...";

    const payload = await postJson("/api/reports/build", {
      odds_path: data.get("odds_path"),
      out_path: data.get("out_path"),
      title: data.get("title"),
      theme: data.get("theme"),
      dry_run: true,
    });

    writeJson(reportOutput, payload);
  });
}

if (runForm && runResult) {
  let selectedDryRun = true;
  runForm.querySelectorAll("button[data-dry-run]").forEach((button) => {
    button.addEventListener("click", () => {
      selectedDryRun = button.dataset.dryRun === "true";
    });
  });

  runForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(runForm);
    runResult.textContent = "创建中...";
    const timeoutValue = Number(data.get("timeout") || 60);

    const payload = await postJson("/api/runs", {
      nums: data.get("nums"),
      title: data.get("title"),
      theme: data.get("theme"),
      timeout: Number.isFinite(timeoutValue) ? timeoutValue : 60,
      dry_run: selectedDryRun,
      background: !selectedDryRun,
    });

    renderRunResult(payload);
    await refreshRuns();
    if (!selectedDryRun && payload.run_id && !TERMINAL_STATUSES.has(payload.status)) {
      pollRun(payload.run_id);
    }
  });
}

function renderDiscoverResult(payload) {
  if (!discoverResult) {
    return;
  }
  const validNums = payload.valid_nums || [];
  const invalid = payload.invalid || {};
  const validList = validNums.length
    ? validNums.map((num) => `
        <label class="check-row">
          <input type="checkbox" value="${escapeHtml(num)}" checked>
          <span>${escapeHtml(num)}</span>
        </label>
      `).join("")
    : '<p class="muted">没有可用编号</p>';
  const invalidEntries = Object.entries(invalid);
  const invalidList = invalidEntries.length
    ? `<ul>${invalidEntries.map(([num, reason]) => `<li><strong>${escapeHtml(num)}</strong> · ${escapeHtml(reason)}</li>`).join("")}</ul>`
    : '<p class="muted">没有不可用编号</p>';
  discoverResult.innerHTML = `
    <p>${escapeHtml(payload.summary || "检查完成")}</p>
    <div class="discover-grid">
      <div>
        <h3>可用编号</h3>
        ${validList}
      </div>
      <div>
        <h3>不可用编号</h3>
        ${invalidList}
      </div>
    </div>
  `;
  if (useSelectedNumsButton) {
    useSelectedNumsButton.disabled = validNums.length === 0;
  }
}

if (discoverForm && discoverResult) {
  discoverForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(discoverForm);
    const timeoutValue = Number(data.get("timeout") || 60);
    discoverResult.textContent = "自动抓取已停用（无数据授权记录），接口返回 410。请改用数据导入入口。";
    if (useSelectedNumsButton) {
      useSelectedNumsButton.disabled = true;
    }
  });
}

if (useSelectedNumsButton && runForm) {
  useSelectedNumsButton.addEventListener("click", () => {
    const selected = Array.from(discoverResult.querySelectorAll('input[type="checkbox"]:checked')).map((item) => item.value);
    const numsInput = runForm.querySelector('input[name="nums"]');
    if (numsInput && selected.length) {
      numsInput.value = selected.join(" ");
      numsInput.focus();
    }
  });
}

if (runsFilterForm) {
  runsFilterForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    await refreshRuns();
  });
}

if (adminUsageButton && adminUsageOutput) {
  adminUsageButton.addEventListener("click", async () => {
    adminUsageOutput.textContent = "读取中...";
    writeJson(adminUsageOutput, await getJson("/api/admin/usage"));
  });
}

if (adminUsersButton && adminUsersOutput) {
  adminUsersButton.addEventListener("click", refreshAdminUsers);
}

if (adminUserCreateForm && adminUsersOutput) {
  adminUserCreateForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(adminUserCreateForm);
    const payload = await postJson("/api/admin/users", {
      username: data.get("username"),
      role: data.get("role"),
      plan: data.get("plan"),
      run_quota: Number(data.get("run_quota") || 0),
    });
    if (payload.http_error) {
      renderAdminUsers(payload);
      return;
    }
    const summary = await getJson("/api/admin/users");
    renderAdminUsers(summary, payload.token || "");
  });
}

if (refreshRunsButton) {
  refreshRunsButton.addEventListener("click", refreshRuns);
}

if (isDesktopMode) {
  refreshDesktopDataStatus();
} else if (desktopDataPanel) {
  desktopDataPanel.hidden = true;
}
const ODDS_IMPORT_SAMPLE = {
  matches: {
    "001": { "主队": "示例主队", "客队": "示例客队", "胜平负": { "胜": 2.0, "平": 3.2, "负": 3.6 } },
  },
};

if (oddsImportSampleButton && oddsImportForm) {
  oddsImportSampleButton.addEventListener("click", () => {
    const textArea = oddsImportForm.querySelector('textarea[name="payload_text"]');
    if (textArea) {
      textArea.value = JSON.stringify(ODDS_IMPORT_SAMPLE, null, 2);
    }
    const declaration = oddsImportForm.querySelector('input[name="source_declaration"]');
    if (declaration && !declaration.value) {
      declaration.value = "合成样例数据（非真实赛事数据）";
    }
    if (oddsImportResult) {
      oddsImportResult.textContent = "已填入合成样例，确认来源声明后点击导入。";
    }
  });
}

function renderOddsImportResult(payload) {
  if (!oddsImportResult) {
    return;
  }
  if (payload.http_error) {
    const detail = typeof payload.detail === "string" ? payload.detail : JSON.stringify(payload.detail || payload);
    oddsImportResult.textContent = `导入失败（${payload.status_code}）：${detail}`;
    return;
  }
  const health = payload.health || {};
  const validNums = Array.isArray(health.valid_nums) ? health.valid_nums.join("、") : "";
  const ledgerCount = (payload.ledger_prediction_ids || []).length;
  oddsImportResult.innerHTML = `
    <p><strong>导入成功</strong> · ${escapeHtml(payload.import_id || "")}</p>
    <p>${escapeHtml(health.summary || "")}${validNums ? ` · 有效编号：${escapeHtml(validNums)}` : ""}</p>
    <p>来源声明（仅留痕）：${escapeHtml(payload.source_declaration || "")}</p>
    <p>已记入结算账本 ${ledgerCount} 笔预测，可在下方「结算账本」回填赛果；报告也已出现在历史报告中。</p>
    <div class="run-links">${openReportButton(payload.report_url, "打开导入报告")}${previewButton(payload.report_url, payload.import_id)}</div>
    <div class="report-preview" id="report-preview-${escapeHtml(payload.import_id || "")}" hidden></div>
  `;
}

if (oddsImportForm && oddsImportResult) {
  oddsImportForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(oddsImportForm);
    const sourceDeclaration = String(data.get("source_declaration") || "").trim();
    if (!sourceDeclaration) {
      oddsImportResult.textContent = "请先填写来源声明。";
      return;
    }
    let rawText = String(data.get("payload_text") || "").trim();
    const file = data.get("payload_file");
    if (file && file.size > 0) {
      if (file.size > 1000000) {
        oddsImportResult.textContent = "文件超过 1MB 上限，未导入。";
        return;
      }
      rawText = await file.text();
    }
    if (!rawText) {
      oddsImportResult.textContent = "请选择 JSON 文件或粘贴 JSON 内容。";
      return;
    }
    if (new Blob([rawText]).size > 1000000) {
      oddsImportResult.textContent = "导入内容超过 1MB 上限，未导入。";
      return;
    }
    let payload;
    try {
      payload = JSON.parse(rawText);
    } catch (_error) {
      oddsImportResult.textContent = "JSON 解析失败，请检查格式后重试。";
      return;
    }
    oddsImportResult.textContent = "导入中...";
    const result = await postJson("/api/odds/import", {
      payload,
      source_declaration: sourceDeclaration,
      title: String(data.get("title") || ""),
    });
    renderOddsImportResult(result);
    if (!result.http_error) {
      await refreshRuns();
      await refreshLedger();
    }
  });
}

function renderLedgerCalibration(stats) {
  if (!ledgerCalibration) {
    return;
  }
  if (stats.http_error) {
    ledgerCalibration.innerHTML = `<p class="muted">校准统计读取失败（${stats.status_code}）：${escapeHtml(stats.detail || "unknown error")}。请先在页面顶部保存 Token。</p>`;
    return;
  }
  const fmt = (value) => (value === null || value === undefined ? "—" : Number(value).toFixed(4));
  const bins = (stats.bins || [])
    .map((bin) => `<span>${escapeHtml(bin.range)}：${bin.count} 个 · 均值 ${fmt(bin.mean_probability)} · 实际 ${fmt(bin.observed_rate)}</span>`)
    .join("");
  ledgerCalibration.innerHTML = `
    <div class="ledger-stats">
      <span>已记录预测 ${Number(stats.predictions_recorded || 0)}</span>
      <span>已结算 ${Number(stats.settled || 0)}</span>
      <span>待回填 ${Number(stats.pending || 0)}</span>
      <span>Brier ${fmt(stats.brier)}</span>
      <span>Log-loss ${fmt(stats.log_loss)}</span>
      <span>最高概率命中率 ${stats.argmax_accuracy === null || stats.argmax_accuracy === undefined ? "—" : `${(stats.argmax_accuracy * 100).toFixed(1)}%`}</span>
      <span>哈希链 ${stats.chain_valid ? "完整" : "异常"}</span>
    </div>
    ${bins ? `<div class="ledger-bins">${bins}</div>` : ""}
    <p class="muted">${escapeHtml(stats.sample_note || "")}</p>
  `;
}

function renderLedgerList(payload) {
  if (!ledgerList) {
    return;
  }
  if (payload.http_error) {
    ledgerList.innerHTML = `<p class="muted">账本读取失败（${payload.status_code}）：${escapeHtml(payload.detail || "unknown error")}</p>`;
    return;
  }
  const predictions = payload.predictions || [];
  if (!predictions.length) {
    ledgerList.innerHTML = '<p class="muted">暂无预测记录；导入真实数据后会自动记账。</p>';
    return;
  }
  const rows = predictions
    .map((item) => {
      const probs = Object.entries(item.probabilities || {})
        .map(([label, p]) => `${escapeHtml(label)} ${(Number(p) * 100).toFixed(1)}%`)
        .join(" · ");
      const action = item.settled
        ? `<span class="ledger-outcome">赛果：${escapeHtml(item.outcome)}</span>`
        : `<label class="ledger-settle">赛果
            <select data-ledger-outcome="${escapeHtml(item.prediction_id)}">
              <option value="胜">胜</option><option value="平">平</option><option value="负">负</option>
            </select>
          </label>
          <button type="button" class="secondary-button ledger-settle-button" data-prediction-id="${escapeHtml(item.prediction_id)}">回填</button>`;
      return `
        <article class="run-row ledger-row">
          <div>
            <strong>${escapeHtml(item.match_num)} · ${escapeHtml(item.home)} vs ${escapeHtml(item.away)}</strong>
            <p>${probs}（去水市场隐含概率）· 记录 ${escapeHtml(formatFriendlyDate(item.recorded_at))}</p>
          </div>
          <div class="run-links">${action}</div>
        </article>
      `;
    })
    .join("");
  ledgerList.innerHTML = rows;
}

async function refreshLedger() {
  if (!ledgerList && !ledgerCalibration) {
    return;
  }
  const [predictions, calibration] = await Promise.all([
    getJson("/api/ledger/predictions"),
    getJson("/api/ledger/calibration"),
  ]);
  renderLedgerList(predictions);
  renderLedgerCalibration(calibration);
}

if (ledgerRefreshButton) {
  ledgerRefreshButton.addEventListener("click", refreshLedger);
}

document.addEventListener("click", async (event) => {
  const button = event.target.closest(".ledger-settle-button");
  if (!button) {
    return;
  }
  const predictionId = button.dataset.predictionId;
  const select = document.querySelector(`select[data-ledger-outcome="${CSS.escape(predictionId)}"]`);
  if (!predictionId || !select) {
    return;
  }
  button.disabled = true;
  const payload = await postJson("/api/ledger/results", {
    prediction_id: predictionId,
    outcome: select.value,
  });
  if (payload.http_error) {
    window.alert(`回填失败（${payload.status_code}）：${payload.detail || "unknown error"}`);
    button.disabled = false;
    return;
  }
  await refreshLedger();
});

refreshRuns();
refreshLedger();

// Built-in model: history import, status, walk-forward backtest.
async function refreshModelStatus() {
  const node = document.querySelector("#model-status");
  if (!node) return;
  try {
    const status = await getJson("/api/model/status");
    node.textContent = status.available
      ? `模型已训练：${status.train_matches} 场 · ${status.teams} 队 · 数据截止 ${status.data_cutoff} · 融合权重 市场70%/DC20%/Elo10%`
      : (status.note || "模型未训练");
  } catch (error) {
    node.textContent = "模型状态读取失败，请确认顶部 Token 已保存。";
  }
}
const historyImportForm = document.querySelector("#history-import-form");
if (historyImportForm) {
  historyImportForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const resultNode = document.querySelector("#history-import-result");
    const formData = new FormData(historyImportForm);
    let text = String(formData.get("payload_text") || "").trim();
    const file = formData.get("payload_file");
    if (!text && file && file.size) text = await file.text();
    let payload;
    try { payload = JSON.parse(text); } catch { resultNode.textContent = "JSON 解析失败，请检查格式。"; return; }
    resultNode.textContent = "训练中...";
    const result = await postJson("/api/history/import", {
      payload,
      source_declaration: String(formData.get("source_declaration") || ""),
    });
    resultNode.textContent = result.http_error
      ? `导入失败（${result.status_code}）：${result.detail || "未知错误"}`
      : `训练完成：${result.train_matches} 场 · ${result.teams} 队 · 数据截止 ${result.data_cutoff}。现在导入赛事数据即可看双源对照。`;
    refreshModelStatus();
  });
}
const modelBacktestButton = document.querySelector("#model-backtest-button");
if (modelBacktestButton) {
  modelBacktestButton.addEventListener("click", async () => {
    const resultNode = document.querySelector("#history-import-result");
    resultNode.textContent = "回测中（walk-forward）...";
    const result = await postJson("/api/model/backtest", {});
    if (result.http_error) { resultNode.textContent = `回测失败（${result.status_code}）：${result.detail || ""}`; return; }
    if (!result.ok) { resultNode.textContent = result.reason; return; }
    const dc = result.by_source.model_dc, elo = result.by_source.model_elo;
    resultNode.textContent = `回测 ${result.evaluated} 场（${result.first_evaluated_date} 至 ${result.last_evaluated_date}）：DC log-loss ${dc.log_loss} / Brier ${dc.brier} / RPS ${dc.rps}；Elo log-loss ${elo.log_loss}。${result.calibration_gate.reason}`;
  });
}
refreshModelStatus();
