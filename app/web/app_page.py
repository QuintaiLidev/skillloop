from __future__ import annotations

from fastapi import APIRouter, Request, status
from starlette.responses import HTMLResponse

router: APIRouter = APIRouter(tags=["App"])

APP_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>SkillLoop</title>
  <style>
    :root {
      color-scheme: light;
      --bg: #f6f7f9;
      --surface: #ffffff;
      --text: #17202a;
      --muted: #5d6875;
      --border: #d9dee5;
      --accent: #1d6f5f;
      --accent-strong: #15584c;
      --danger-bg: #fff0f0;
      --danger: #9f2424;
      --success-bg: #edf8f1;
      --success: #176a3a;
      --shadow: 0 10px 30px rgba(18, 28, 45, 0.08);
    }

    * {
      box-sizing: border-box;
    }

    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      font-size: 16px;
      line-height: 1.5;
    }

    main {
      width: min(100%, 520px);
      min-height: 100vh;
      margin: 0 auto;
      padding: 24px 18px 36px;
    }

    header {
      margin-bottom: 18px;
    }

    h1,
    h2,
    p {
      margin: 0;
    }

    h1 {
      font-size: 2rem;
      line-height: 1.1;
      letter-spacing: 0;
    }

    .tab-bar {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 6px;
      margin: 0 0 14px;
      padding: 4px;
      border: 1px solid var(--border);
      border-radius: 8px;
      background: #edf1f2;
    }

    .tab-button {
      min-height: 42px;
      border: 0;
      border-radius: 6px;
      background: transparent;
      color: var(--muted);
      font: inherit;
      font-size: 0.95rem;
      font-weight: 700;
      cursor: pointer;
      touch-action: manipulation;
    }

    .tab-button.active,
    .tab-button[aria-selected="true"] {
      background: var(--surface);
      color: var(--accent-strong);
      font-weight: 800;
      box-shadow: 0 1px 5px rgba(18, 28, 45, 0.08);
    }

    .training-link { display: block; margin-bottom: 14px; padding: 12px; text-align: center;
      border: 1px solid var(--border); border-radius: 8px; color: var(--accent-strong); background: var(--surface); font-weight: 700; }
    #trainingPicker { margin: 0 0 14px; padding: 14px; min-width: 0; }
    #trainingPicker label { display: block; margin-top: 12px; font-weight: 700; }
    #trainingPicker select { display: block; width: 100%; max-width: 100%; min-height: 42px; font: inherit; }
    .training-mode .tab-bar, .training-mode #careerTrainingLink,
    .training-mode #scheduledRating, .training-mode #scheduledInfo,
    .training-mode .card-actions, .training-mode .presentation-heading,
    .training-mode #scoreAnswerButton, .training-mode #aiScoreAnswerButton,
    .training-mode #deepScoreAnswerButton, .training-mode #scoreResult { display: none; }
    .tab-panel {
      display: block;
    }

    .status-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      min-height: 28px;
      margin-bottom: 14px;
      color: var(--muted);
      font-size: 0.95rem;
    }

    .mode {
      padding: 3px 10px;
      border: 1px solid var(--border);
      border-radius: 999px;
      background: var(--surface);
      color: var(--text);
      font-size: 0.9rem;
    }

    .panel {
      border: 1px solid var(--border);
      border-radius: 8px;
      background: var(--surface);
      box-shadow: var(--shadow);
    }

    .card {
      padding: 18px;
    }

    .meta {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin: 0 0 14px;
    }

    .chip {
      min-height: 28px;
      padding: 4px 9px;
      border-radius: 999px;
      background: #eef2f4;
      color: #34404c;
      font-size: 0.86rem;
    }

    .title {
      margin-bottom: 16px;
      font-size: 1.45rem;
      line-height: 1.2;
      letter-spacing: 0;
    }

    .section {
      margin-top: 16px;
      padding-top: 16px;
      border-top: 1px solid var(--border);
    }

    .section h2 {
      margin-bottom: 8px;
      color: var(--muted);
      font-size: 0.95rem;
      font-weight: 700;
    }

    .question,
    .answer {
      white-space: pre-wrap;
      word-break: break-word;
    }

    .answer {
      display: none;
      margin-top: 10px;
      padding: 13px;
      border-radius: 8px;
      background: #f3f7f5;
    }

    .schedule-info {
      display: grid;
      gap: 7px;
      padding: 12px;
      border-radius: 8px;
      background: #f7faf8;
      color: var(--text);
      font-size: 0.92rem;
    }

    .schedule-row {
      display: flex;
      justify-content: space-between;
      gap: 12px;
      border-bottom: 1px solid #e7ece9;
      padding-bottom: 6px;
    }

    .schedule-row:last-child {
      border-bottom: 0;
      padding-bottom: 0;
    }

    .schedule-row strong {
      flex: 0 0 auto;
      color: var(--muted);
      font-weight: 700;
    }

    .schedule-row span {
      min-width: 0;
      text-align: right;
      word-break: break-word;
    }

    .answer.visible {
      display: block;
    }

    .answer-toggle,
    .answer-score-button,
    .rating-button {
      width: 100%;
      min-height: 48px;
      border: 0;
      border-radius: 8px;
      font: inherit;
      font-weight: 700;
      cursor: pointer;
      touch-action: manipulation;
    }

    .answer-toggle {
      margin-top: 14px;
      background: #e7eee9;
      color: var(--accent-strong);
    }

    .answer-score-button {
      margin-top: 10px;
      background: #eef3ff;
      color: #2451a6;
    }

    .technical-panel {
      margin-top: 18px;
      padding-top: 14px;
      border-top: 1px solid var(--border);
    }

    .technical-panel h3, .presentation-heading { margin: 12px 0 6px; }
    .technical-panel select {
      width: 100%;
      min-height: 44px;
      font: inherit;
      margin-top: 6px;
    }
    .technical-hint { font-size: .9rem; overflow-wrap: anywhere; }
    .technical-evidence { overflow-wrap: anywhere; }
    .technical-evidence blockquote { white-space: pre-wrap; margin: 8px 0; }
    #cancelScoreButton { margin-top: 10px; }

    .score-result {
      display: none;
      margin-top: 12px;
      padding: 12px;
      border: 1px solid #cbd8ff;
      border-radius: 8px;
      background: #f7f9ff;
      color: var(--text);
    }

    .score-result.visible {
      display: block;
    }

    .score-result h3 {
      margin: 0 0 8px;
      font-size: 1.08rem;
    }

    .score-result ul {
      margin: 6px 0 10px 20px;
      padding: 0;
    }

    .score-example-pre {
      margin: 8px 0 10px;
      padding: 10px;
      border: 1px solid #dfe7ff;
      border-radius: 8px;
      background: #ffffff;
      white-space: pre-wrap;
      word-break: break-word;
      font: 0.92rem/1.5 ui-monospace, SFMono-Regular, Consolas, monospace;
    }

    .score-risk {
      color: var(--danger);
      font-weight: 700;
    }

    .answer-toggle:disabled,
    .answer-score-button:disabled,
    .rating-button:disabled {
      cursor: wait;
      opacity: 0.58;
    }

    .answer-input {
      width: 100%;
      min-height: 96px;
      resize: vertical;
      padding: 12px;
      border: 1px solid var(--border);
      border-radius: 8px;
      color: var(--text);
      font: inherit;
    }

    .rating-list {
      display: grid;
      gap: 10px;
      margin-top: 12px;
    }

    .rating-button {
      background: var(--accent);
      color: #ffffff;
      text-align: left;
      padding: 12px 14px;
    }

    .rating-button:active {
      transform: translateY(1px);
    }

    .notice,
    .empty,
    .error {
      padding: 14px;
      border-radius: 8px;
      margin-bottom: 14px;
    }

    .notice {
      display: none;
      background: var(--success-bg);
      color: var(--success);
    }

    .notice.visible {
      display: block;
    }

    .error {
      display: none;
      background: var(--danger-bg);
      color: var(--danger);
    }

    .error.visible {
      display: block;
    }

    .empty {
      color: var(--muted);
      text-align: center;
    }

    .done-section {
      margin-top: 18px;
      padding: 16px;
    }

    .review-section {
      margin-top: 30px;
    }

    .done-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 12px;
    }

    .done-header h2 {
      font-size: 1.08rem;
      line-height: 1.2;
    }

    .done-header .review-section-title {
      font-size: 1.32rem;
      line-height: 1.18;
      font-weight: 800;
      color: var(--text);
    }

    .done-loading {
      color: var(--muted);
      font-size: 0.9rem;
    }

    .done-list {
      display: grid;
      gap: 12px;
    }

    .done-item {
      padding: 13px;
      border: 1px solid var(--border);
      border-radius: 8px;
      background: #fbfcfd;
    }

    .done-title {
      margin-bottom: 8px;
      font-size: 1rem;
      line-height: 1.35;
    }

    .done-meta {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-bottom: 10px;
    }

    .done-toggle {
      width: 100%;
      min-height: 42px;
      border: 0;
      border-radius: 8px;
      background: #e7eee9;
      color: var(--accent-strong);
      font: inherit;
      font-weight: 700;
      cursor: pointer;
      touch-action: manipulation;
    }

    .card-actions {
      display: grid;
      gap: 10px;
      margin-top: 12px;
    }

    .edit-card-button,
    .edit-save-button,
    .edit-cancel-button {
      min-height: 42px;
      border: 0;
      border-radius: 8px;
      font: inherit;
      font-weight: 700;
      cursor: pointer;
      touch-action: manipulation;
    }

    .edit-card-button {
      width: 100%;
      background: #f1eee6;
      color: #6b4f18;
    }

    .card-edit-form {
      display: grid;
      gap: 10px;
      margin-top: 12px;
      padding: 12px;
      border: 1px solid var(--border);
      border-radius: 8px;
      background: #fffdf8;
    }

    .card-edit-form label {
      display: grid;
      gap: 5px;
      color: var(--muted);
      font-size: 0.9rem;
      font-weight: 700;
    }

    .card-edit-form input,
    .card-edit-form textarea {
      width: 100%;
      border: 1px solid var(--border);
      border-radius: 8px;
      color: var(--text);
      font: inherit;
      font-weight: 400;
      padding: 10px;
      background: #ffffff;
    }

    .card-edit-form textarea {
      min-height: 86px;
      resize: vertical;
    }

    .edit-form-actions {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 10px;
    }

    .edit-save-button {
      background: var(--accent);
      color: #ffffff;
    }

    .edit-cancel-button {
      background: #e7eee9;
      color: var(--accent-strong);
    }

    .edit-form-error {
      display: none;
      padding: 10px;
      border-radius: 8px;
      background: var(--danger-bg);
      color: var(--danger);
      font-size: 0.92rem;
    }

    .edit-form-error.visible {
      display: block;
    }

    .done-detail {
      display: none;
      margin-top: 10px;
      padding: 12px;
      border-radius: 8px;
      background: #f3f7f5;
    }

    .done-detail.visible {
      display: block;
    }

    .done-schedule {
      margin: 10px 0 12px;
    }

    .done-detail-title {
      display: block;
      margin-bottom: 8px;
      color: var(--muted);
      font-size: 0.9rem;
    }

    .done-block + .done-block {
      margin-top: 10px;
    }

    .done-block strong {
      display: block;
      margin-bottom: 4px;
      color: var(--muted);
      font-size: 0.9rem;
    }

    .done-block p {
      white-space: pre-wrap;
      word-break: break-word;
    }

    .hidden {
      display: none;
    }
  </style>
</head>
<body>
  <main>
    <header>
      <h1>SkillLoop</h1>
    </header>

    <nav class="tab-bar" aria-label="复习模块">
      <button class="tab-button active" type="button" data-tab="today" aria-selected="true">今日复习</button>
      <button class="tab-button" type="button" data-tab="done" aria-selected="false">今日已练</button>
      <button class="tab-button" type="button" data-tab="history" aria-selected="false">历史记录</button>
    </nav>

    <a class="training-link" id="careerTrainingLink" href="/app?training=true">职业训练中心 · 自主选题</a>
    <section id="trainingPicker" class="panel hidden" aria-label="职业训练中心">
      <a href="/app">返回今日复习</a>
      <h2>职业训练中心</h2>
      <p>按职业和主题自主选择已激活且内容与专业评分标准完全匹配的题目。专项训练不会修改复习进度、掌握度或历史记录。</p>
      <label for="trainingRole">职业</label>
      <select id="trainingRole" disabled><option value="">请选择职业</option></select>
      <label for="trainingCategory">技能 / 主题</label>
      <select id="trainingCategory" disabled><option value="">全部主题</option></select>
      <label for="trainingCard">题目</label>
      <select id="trainingCard" disabled><option value="">请选择题目</option></select>
      <p id="trainingStatus" role="status">加载题库中...</p>
    </section>
    <div id="successMessage" class="notice" role="status"></div>
    <div id="errorMessage" class="error" role="alert"></div>

    <section id="todayReviewPanel" class="tab-panel" data-tab-panel="today">
      <div class="status-row" aria-live="polite">
        <span id="loadingText">加载中...</span>
        <span id="modeText" class="mode hidden">mode: due</span>
      </div>

      <section id="emptyState" class="panel empty hidden">今天没有需要复习的内容。</section>

      <section id="cardPanel" class="panel card hidden" aria-live="polite">
        <div class="meta">
          <span id="categoryText" class="chip"></span>
          <span id="difficultyText" class="chip"></span>
          <span id="masteryText" class="chip"></span>
        </div>

        <h2 id="cardTitle" class="title"></h2>

        <div class="card-actions">
          <button id="editCurrentCardButton" class="edit-card-button" type="button">编辑卡片</button>
          <div id="currentEditContainer"></div>
        </div>

        <div class="section" id="scheduledInfo">
          <h2>调度信息</h2>
          <div id="scheduleInfo" class="schedule-info"></div>
        </div>

        <div class="section">
          <h2>题目</h2>
          <p id="questionText" class="question"></p>
        </div>

        <div class="section">
          <button id="showAnswerButton" class="answer-toggle" type="button">显示答案</button>
          <div id="answerText" class="answer"></div>
        </div>

        <div class="section">
          <h2>答题记录</h2>
          <textarea
            id="answerInput"
            class="answer-input"
            name="answer_text"
            autocomplete="off"
            placeholder="先写下或粘贴你的回答，再点击答题评分"
          ></textarea>
          <section class="technical-panel" aria-labelledby="technicalHeading">
            <h3 id="technicalHeading">技术评分</h3>
            <p class="technical-hint">仅评估技术内容。模型判断可能有误，不改变复习状态或掌握度。取消等待不保证停止服务器处理。</p>
            <p id="technicalStatus" class="technical-hint" role="status">正在检查题目是否支持技术评分...</p>
            <label for="technicalRole">适用职业／题目规范</label>
            <select id="technicalRole" disabled><option value="">请选择</option></select>
            <button id="technicalScoreButton" class="answer-score-button" type="button" disabled>技术评分</button>
            <div id="technicalResult" class="score-result" aria-live="polite"></div>
          </section>
          <h3 class="presentation-heading">表达／面试呈现评分（旧评分，不代表技术正确性）</h3>
          <button id="scoreAnswerButton" class="answer-score-button" type="button">答题评分</button>
          <button id="aiScoreAnswerButton" class="answer-score-button" type="button">AI快评</button>
          <button id="deepScoreAnswerButton" class="answer-score-button" type="button">深度教练</button>
          <div id="scoreResult" class="score-result" aria-live="polite"></div>
          <button id="cancelScoreButton" class="answer-score-button hidden" type="button">取消等待评分</button>
        </div>

        <div class="section" id="scheduledRating">
          <h2>评价</h2>
          <div class="rating-list" id="ratingButtons">
            <button class="rating-button" type="button" data-rating="dont_know">完全不会</button>
            <button class="rating-button" type="button" data-rating="with_hint">看提示才能完成</button>
            <button class="rating-button" type="button" data-rating="correct_slow">正确但较慢</button>
            <button class="rating-button" type="button" data-rating="correct_explain">正确且能解释</button>
            <button class="rating-button" type="button" data-rating="transfer">能迁移到新场景</button>
          </div>
        </div>
      </section>
    </section>

    <section id="doneTodayPanel" class="panel done-section review-section tab-panel hidden" data-tab-panel="done" aria-live="polite">
      <div class="done-header">
        <h2 class="review-section-title">今日已练</h2>
        <span id="doneLoadingText" class="done-loading">加载中...</span>
      </div>
      <div id="doneEmptyState" class="empty hidden">今天还没有已练习卡片</div>
      <div id="doneList" class="done-list"></div>
    </section>

    <section id="historyPanel" class="panel done-section review-section tab-panel hidden" data-tab-panel="history" aria-live="polite">
      <div class="done-header">
        <h2 class="review-section-title">历史记录</h2>
        <span id="historyLoadingText" class="done-loading">加载中...</span>
      </div>
      <div id="historyEmptyState" class="empty hidden">暂无练习历史</div>
      <div id="historyList" class="done-list"></div>
    </section>
  </main>

  <script>
    const trainingMode = false;
    const state = {
      trainingCards: [],
      currentCard: null,
      cardStartedAt: null,
      submitting: false,
      scoring: false,
      editing: false,
      controlsDisabled: true,
      activeRating: null,
      pendingScore: null,
      optionsRequest: null,
      cardRequest: null,
      technicalOptions: [],
      technicalServiceState: null,
      activeTab: "today",
    };

    const elements = {
      trainingPicker: document.querySelector("#trainingPicker"),
      trainingRole: document.querySelector("#trainingRole"),
      trainingCategory: document.querySelector("#trainingCategory"),
      trainingCard: document.querySelector("#trainingCard"),
      trainingStatus: document.querySelector("#trainingStatus"),
      tabButtons: Array.from(document.querySelectorAll("[data-tab]")),
      todayReviewPanel: document.querySelector("#todayReviewPanel"),
      loadingText: document.querySelector("#loadingText"),
      modeText: document.querySelector("#modeText"),
      successMessage: document.querySelector("#successMessage"),
      errorMessage: document.querySelector("#errorMessage"),
      emptyState: document.querySelector("#emptyState"),
      cardPanel: document.querySelector("#cardPanel"),
      categoryText: document.querySelector("#categoryText"),
      difficultyText: document.querySelector("#difficultyText"),
      masteryText: document.querySelector("#masteryText"),
      scheduleInfo: document.querySelector("#scheduleInfo"),
      cardTitle: document.querySelector("#cardTitle"),
      editCurrentCardButton: document.querySelector("#editCurrentCardButton"),
      currentEditContainer: document.querySelector("#currentEditContainer"),
      questionText: document.querySelector("#questionText"),
      showAnswerButton: document.querySelector("#showAnswerButton"),
      answerText: document.querySelector("#answerText"),
      answerInput: document.querySelector("#answerInput"),
      scoreAnswerButton: document.querySelector("#scoreAnswerButton"),
      aiScoreAnswerButton: document.querySelector("#aiScoreAnswerButton"),
      deepScoreAnswerButton: document.querySelector("#deepScoreAnswerButton"),
      scoreResult: document.querySelector("#scoreResult"),
      technicalStatus: document.querySelector("#technicalStatus"),
      technicalRole: document.querySelector("#technicalRole"),
      technicalScoreButton: document.querySelector("#technicalScoreButton"),
      technicalResult: document.querySelector("#technicalResult"),
      cancelScoreButton: document.querySelector("#cancelScoreButton"),
      ratingButtons: Array.from(document.querySelectorAll("[data-rating]")),
      doneTodayPanel: document.querySelector("#doneTodayPanel"),
      doneLoadingText: document.querySelector("#doneLoadingText"),
      doneEmptyState: document.querySelector("#doneEmptyState"),
      doneList: document.querySelector("#doneList"),
      historyPanel: document.querySelector("#historyPanel"),
      historyLoadingText: document.querySelector("#historyLoadingText"),
      historyEmptyState: document.querySelector("#historyEmptyState"),
      historyList: document.querySelector("#historyList"),
    };

    elements.scoreAnswerButton.textContent = "规则评分";
    elements.aiScoreAnswerButton.textContent = "AI快评";
    elements.deepScoreAnswerButton.textContent = "深度教练";
    let successMessageTimer = null;

    function setText(element, value) {
      element.textContent = value || "";
    }

    function formatValue(value) {
      return String(value || "").replace(/_/g, " ");
    }

    function formatDateTime(value) {
      if (!value) {
        return "暂无";
      }
      const date = new Date(value);
      if (Number.isNaN(date.getTime())) {
        return "暂无";
      }
      return date.toLocaleString();
    }

    function formatOptionalDateTime(value) {
      const formatted = formatDateTime(value);
      return formatted === "暂无" ? "" : formatted;
    }

    const masteryLabels = {
      new: "新题",
      learning: "学习中",
      familiar: "熟悉中",
      reviewing: "巩固中",
      mastered: "已掌握",
    };

    const ratingLabels = {
      dont_know: "完全不会",
      with_hint: "看提示才会",
      correct_slow: "答对但慢",
      correct_explain: "能讲清楚",
      transfer: "能迁移应用",
    };

    function formatMappedValue(value, labels) {
      if (!value) {
        return "暂无";
      }
      return labels[value] || formatValue(value);
    }

    function formatCount(value) {
      if (value === 0) {
        return "0";
      }
      if (value === null || value === undefined || value === "") {
        return "暂无";
      }
      return String(value);
    }

    function createScheduleRow(label, value) {
      const row = document.createElement("div");
      row.className = "schedule-row";

      const title = document.createElement("strong");
      title.textContent = label;

      const content = document.createElement("span");
      content.textContent = value || "暂无";

      row.append(title, content);
      return row;
    }

    function fillScheduleInfo(container, card, latestAttempt = null) {
      const rows = [];
      if (latestAttempt) {
        rows.push(
          createScheduleRow(
            "本次评价",
            formatMappedValue(latestAttempt.rating, ratingLabels)
          )
        );
      }

      rows.push(
        createScheduleRow("掌握状态", formatMappedValue(card.mastery_level, masteryLabels)),
        createScheduleRow("连续正确", formatCount(card.consecutive_correct_count)),
        createScheduleRow("错误次数", formatCount(card.total_error_count)),
        createScheduleRow("上次练习", formatDateTime(card.last_practiced_at)),
        createScheduleRow("下次复习", formatDateTime(card.next_review_at))
      );
      container.replaceChildren(...rows);
    }

    function showError(message) {
      setText(elements.errorMessage, message);
      elements.errorMessage.classList.add("visible");
    }

    function clearError() {
      setText(elements.errorMessage, "");
      elements.errorMessage.classList.remove("visible");
    }

    function showSuccess(message, durationMs = 1800) {
      window.clearTimeout(successMessageTimer);
      setText(elements.successMessage, message);
      elements.successMessage.classList.add("visible");
      successMessageTimer = window.setTimeout(() => {
        clearSuccess();
      }, durationMs);
    }

    function clearSuccess() {
      window.clearTimeout(successMessageTimer);
      successMessageTimer = null;
      setText(elements.successMessage, "");
      elements.successMessage.classList.remove("visible");
    }

    function setLoading(isLoading) {
      elements.loadingText.textContent = isLoading ? "加载中..." : "";
    }

    function selectedTechnicalOption() {
      const value = elements.technicalRole.value;
      return value === "" ? null : state.technicalOptions[Number(value)] || null;
    }

    function syncControls() {
      const disabled = state.controlsDisabled || state.submitting || state.editing || !state.currentCard;
      const scoreDisabled = disabled || state.scoring;
      elements.showAnswerButton.disabled = disabled;
      elements.editCurrentCardButton.disabled = trainingMode || scoreDisabled;
      elements.scoreAnswerButton.disabled = scoreDisabled;
      elements.aiScoreAnswerButton.disabled = scoreDisabled;
      elements.deepScoreAnswerButton.disabled = scoreDisabled;
      elements.technicalRole.disabled = disabled || state.technicalServiceState !== "configured"
        || !state.technicalOptions.length;
      elements.technicalScoreButton.disabled = scoreDisabled
        || state.technicalServiceState !== "configured" || !selectedTechnicalOption();
      elements.cancelScoreButton.classList.toggle("hidden", !state.scoring);
      elements.cancelScoreButton.disabled = !state.scoring;
      elements.ratingButtons.forEach((button) => {
        if (!button.dataset.originalText) {
          button.dataset.originalText = button.textContent;
        }
        button.disabled = trainingMode || scoreDisabled;
        button.textContent =
          state.submitting && state.activeRating === button.dataset.rating
            ? "提交中..."
            : button.dataset.originalText;
      });
      elements.scoreAnswerButton.textContent = "规则评分";
      elements.aiScoreAnswerButton.textContent = "AI快评";
      elements.deepScoreAnswerButton.textContent = "深度教练";
      elements.technicalScoreButton.textContent = "技术评分";
      const pending = state.pendingScore;
      if (pending?.kind === "technical") {
        elements.technicalScoreButton.textContent = "技术评估中...";
      } else if (pending) {
        const button = pending.mode === "ai_deep" ? elements.deepScoreAnswerButton
          : pending.mode === "ai_quick" ? elements.aiScoreAnswerButton : elements.scoreAnswerButton;
        button.textContent = getScoreLoadingText(pending.mode);
      }
    }

    function setButtonsDisabled(disabled, activeRating = null) {
      state.controlsDisabled = disabled;
      state.activeRating = activeRating;
      syncControls();
    }

    function clearScorePane(pane) {
      pane.replaceChildren();
      pane.classList.remove("visible");
    }

    function invalidateScores(kind = null) {
      const pending = state.pendingScore;
      if (pending && (!kind || pending.kind === kind)) {
        state.pendingScore = null;
        state.scoring = false;
        pending.controller.abort();
      }
      if (!kind || kind === "legacy") {
        clearScorePane(elements.scoreResult);
      }
      if (!kind || kind === "technical") {
        clearScorePane(elements.technicalResult);
      }
      syncControls();
    }

    function beginScore(kind, answer, mode = null, option = null) {
      const request = {kind, answer, mode, option, card: state.currentCard,
        controller: new AbortController()};
      state.pendingScore = request;
      state.scoring = true;
      syncControls();
      return request;
    }

    function isCurrentScore(request) {
      return state.pendingScore === request && state.currentCard === request.card
        && state.activeTab === "today" && elements.answerInput.value.trim() === request.answer
        && (request.kind !== "technical" || request.option === selectedTechnicalOption());
    }

    function finishScore(request) {
      if (state.pendingScore === request) {
        state.pendingScore = null;
        state.scoring = false;
        syncControls();
      }
    }

    function setActiveTab(tabName) {
      state.activeTab = tabName;
      if (tabName !== "today") {
        clearSuccess();
        if (state.pendingScore) invalidateScores(state.pendingScore.kind);
      }
      elements.todayReviewPanel.classList.toggle("hidden", tabName !== "today");
      elements.doneTodayPanel.classList.toggle("hidden", tabName !== "done");
      elements.historyPanel.classList.toggle("hidden", tabName !== "history");
      elements.tabButtons.forEach((button) => {
        const isActive = button.dataset.tab === tabName;
        button.classList.toggle("active", isActive);
        button.setAttribute("aria-selected", String(isActive));
      });
    }

    class HttpError extends Error {
      constructor(status, message) {
        super(message);
        this.status = status;
      }
    }

    async function fetchJson(url, options = {}) {
      const {timeoutMs = 15000, signal, ...fetchOptions} = options;
      const headers = {
        Accept: "application/json",
        ...(fetchOptions.headers || {}),
      };
      const method = fetchOptions.method || "GET";
      const controller = new AbortController();
      let timedOut = false;
      const abort = () => controller.abort();
      if (signal?.aborted) abort();
      signal?.addEventListener("abort", abort, {once: true});
      const timeoutId = window.setTimeout(() => {
        timedOut = true;
        controller.abort();
      }, timeoutMs);
      try {
        const response = await fetch(url, {
          ...fetchOptions,
          headers,
          credentials: "same-origin",
          signal: controller.signal,
        });
        if (!response.ok) {
          let message = `${response.status} ${response.statusText}`;
          try {
            const data = await response.json();
            if (data.detail) {
              message = Array.isArray(data.detail)
                ? data.detail.map((item) => item.msg || String(item)).join("; ")
                : String(data.detail);
            }
          } catch (error) {
            if (controller.signal.aborted) throw error;
            // Keep the HTTP status message when the response body is not JSON.
          }
          throw new HttpError(response.status, message);
        }
        return await response.json();
      } catch (error) {
        if (signal?.aborted) throw new DOMException("Request cancelled", "AbortError");
        if (timedOut) {
          throw new Error(`${method} ${url} request timed out after ${timeoutMs / 1000}s`);
        }
        if (error instanceof HttpError) throw error;
        const detail = error instanceof Error ? error.message : String(error);
        throw new Error(`${method} ${url} request failed: ${detail}`);
      } finally {
        window.clearTimeout(timeoutId);
        signal?.removeEventListener("abort", abort);
      }
    }

    function resetTechnicalOptions() {
      state.optionsRequest?.controller.abort();
      state.optionsRequest = null;
      state.technicalOptions = [];
      state.technicalServiceState = null;
      const placeholder = document.createElement("option");
      placeholder.value = "";
      placeholder.textContent = "请选择";
      elements.technicalRole.replaceChildren(placeholder);
      setText(elements.technicalStatus, "正在检查题目是否支持技术评分...");
      syncControls();
    }

    function validOptions(result, card) {
      return result?.card_id === card.id
        && ["disabled", "unconfigured", "configured"].includes(result.service_state)
        && (result.counterproof_required === undefined || result.counterproof_required === true)
        && Array.isArray(result.options) && result.options.every(option =>
          typeof option?.role === "string" && typeof option.role_label === "string"
          && typeof option.question_id === "string" && typeof option.revision === "string"
          && /^[a-f0-9]{64}$/.test(option.rubric_sha256)
          && [option.mandatory, option.critical].every(criteria =>
            criteria && typeof criteria === "object" && !Array.isArray(criteria)
            && Object.keys(criteria).length > 0
            && Object.values(criteria).every(value => typeof value === "string")));
    }

    async function loadTechnicalOptions(card) {
      resetTechnicalOptions();
      const request = {card, controller: new AbortController()};
      state.optionsRequest = request;
      const current = () => state.optionsRequest === request && state.currentCard === card;
      try {
        const result = await fetchJson(
          `/api/v1/answer-arena/technical/v1/options?card_id=${card.id}`,
          {signal: request.controller.signal, cache: "no-store"}
        );
        if (!current()) return;
        if (!validOptions(result, card)) throw new Error("Invalid technical options");
        // Do not send a paid request if this client cannot check its answer binding.
        if (result.service_state === "configured" && result.options.length && !globalThis.crypto?.subtle) {
          setText(elements.technicalStatus, "当前浏览器无法核验技术评分，请使用 HTTPS 或本机地址。旧评分仍可使用。");
          return;
        }
        state.technicalServiceState = result.service_state;
        const applicable = trainingMode ? result.options.filter(option => option.role === elements.trainingRole.value) : result.options;
        state.technicalOptions = applicable.map(option => ({...option, counterproof_required: result.counterproof_required === true}));
        applicable.forEach((option, index) => {
          const item = document.createElement("option");
          item.value = String(index);
          item.textContent = `${option.role_label} · ${option.question_id} · v${option.revision}`;
          elements.technicalRole.appendChild(item);
        });
        if (applicable.length === 1) elements.technicalRole.value = "0";
        const message = result.service_state === "disabled" ? "技术评分功能暂未开启。"
          : result.service_state === "unconfigured" ? "技术评分服务尚未配置。"
          : !applicable.length ? "此题暂无对应的技术评估规范；旧评分仍可使用。"
          : result.counterproof_required ? "已找到适用规范；候选通过将额外进行反证核验。"
          : "已找到适用规范；服务已配置，但不保证模型响应成功。";
        setText(elements.technicalStatus, message);
      } catch (error) {
        if (!current()) return;
        setText(elements.technicalStatus, error.status === 401 || error.status === 403
          ? "访问受限，请重新登录或检查权限。"
          : "无法核实技术评分是否适用，请刷新后重试。");
      } finally {
        if (current()) {
          state.optionsRequest = null;
          syncControls();
        }
      }
    }

    function replaceSelect(select, placeholder, rows) {
      const first = document.createElement("option");
      first.value = "";
      first.textContent = placeholder;
      select.replaceChildren(first);
      for (const [value, label] of rows) {
        const option = document.createElement("option");
        option.value = String(value);
        option.textContent = label;
        select.appendChild(option);
      }
      select.value = "";
      select.disabled = !rows.length;
    }

    function resetTrainingCard() {
      state.cardRequest?.controller.abort();
      state.cardRequest = null;
      state.currentCard = null;
      state.cardStartedAt = null;
      invalidateScores();
      resetTechnicalOptions();
      elements.cardPanel.classList.add("hidden");
      setLoading(false);
      clearError();
      clearSuccess();
      setButtonsDisabled(true);
    }

    function filterTrainingCards() {
      resetTrainingCard();
      const role = elements.trainingRole.value;
      const category = elements.trainingCategory.value;
      const rows = state.trainingCards.filter(card => card.roles.includes(role)
        && (!category || category === `category:${card.category}`
          || card.topics.some(topic => category === `topic:${topic}`)));
      replaceSelect(elements.trainingCard, "请选择题目", rows.map(card =>
        [card.card_id, `${card.title} · ${card.difficulty}`]));
      setText(elements.trainingStatus, role ? (rows.length ? `已找到 ${rows.length} 道可评分题目。` : "暂无符合条件的已激活题目。") : "请选择职业。");
    }

    function filterTrainingCategories() {
      const rows = state.trainingCards.filter(card => card.roles.includes(elements.trainingRole.value));
      const categories = [...new Set(rows.map(card => card.category))].sort();
      const topics = [...new Set(rows.flatMap(card => card.topics))].sort();
      replaceSelect(elements.trainingCategory, "全部主题", [
        ...topics.map(topic => [`topic:${topic}`, topic]),
        ...categories.map(category => [`category:${category}`, `分类 · ${category}`]),
      ]);
      filterTrainingCards();
    }

    async function loadTraining() {
      elements.trainingPicker.classList.remove("hidden");
      resetTrainingCard();
      try {
        const {roles, cards} = await fetchJson("/api/v1/answer-arena/technical/v1/training", {cache: "no-store"});
        if (!Array.isArray(roles) || !Array.isArray(cards) ||
            !roles.every(r => typeof r.role === "string" && typeof r.label === "string") ||
            !cards.every(c => Number.isSafeInteger(c.card_id) && c.card_id > 0
              && typeof c.title === "string" && typeof c.category === "string"
              && typeof c.difficulty === "string" && Array.isArray(c.roles)
              && Array.isArray(c.topics) && c.topics.every(topic =>
                typeof topic === "string" && /^[a-z0-9][a-z0-9-]{1,47}$/.test(topic))
              && c.roles.every(role => roles.some(r => r.role === role)))) throw new Error("Invalid training catalog");
        state.trainingCards = cards;
        replaceSelect(elements.trainingRole, "请选择职业", roles.map(role => [role.role, role.label]));
        filterTrainingCategories();
      } catch (error) {
        setText(elements.trainingStatus, "无法加载职业题库，请刷新或重新登录。");
      }
    }

    async function openTrainingCard() {
      resetTrainingCard();
      const id = Number(elements.trainingCard.value);
      const role = elements.trainingRole.value;
      if (!state.trainingCards.some(c => c.card_id === id && c.roles.includes(role))) return;
      const request = {controller: new AbortController()};
      state.cardRequest = request;
      const current = () => state.cardRequest === request;
      setLoading(true);
      try {
        const card = await fetchJson(`/api/v1/cards/${id}`, {signal: request.controller.signal, cache: "no-store"});
        if (!current()) return;
        if (card.id !== id || !card.is_active) throw new Error("题目不可用");
        renderCard(card);
      } catch (error) {
        if (current()) showError("无法加载选中的题目，请刷新后重试。");
      } finally {
        if (current()) { state.cardRequest = null; setLoading(false); }
      }
    }

    async function loadToday() {
      state.cardRequest?.controller.abort();
      const request = {controller: new AbortController()};
      state.cardRequest = request;
      const current = () => state.cardRequest === request;
      clearError();
      state.currentCard = null;
      state.cardStartedAt = null;
      invalidateScores();
      resetTechnicalOptions();
      setLoading(true);
      elements.emptyState.classList.add("hidden");
      elements.cardPanel.classList.add("hidden");
      elements.modeText.classList.add("hidden");
      setButtonsDisabled(true);

      try {
        const today = await fetchJson(
          "/api/v1/reviews/today?limit=10",
          {timeoutMs: 15000, signal: request.controller.signal}
        );
        if (!current()) return;
        elements.modeText.textContent = `mode: ${today.mode}`;
        elements.modeText.classList.remove("hidden");

        if (!today.items.length) {
          elements.emptyState.classList.remove("hidden");
          return;
        }

        const summary = today.items[0];
        const detail = await fetchJson(
          `/api/v1/cards/${summary.id}`,
          {timeoutMs: 15000, signal: request.controller.signal}
        );
        if (current()) renderCard(detail);
      } catch (error) {
        if (current()) showError(`加载失败：${error.message}`);
      } finally {
        if (current()) {
          state.cardRequest = null;
          setLoading(false);
        }
      }
    }

    async function loadDoneToday() {
      elements.doneLoadingText.textContent = "加载中...";
      elements.doneEmptyState.classList.add("hidden");
      elements.doneList.replaceChildren();

      try {
        const doneToday = await fetchJson("/api/v1/reviews/done-today?limit=20");
        if (!doneToday.items.length) {
          elements.doneEmptyState.classList.remove("hidden");
          return;
        }

        doneToday.items.forEach((item) => {
          elements.doneList.appendChild(renderDoneItem(item));
        });
      } catch (error) {
        showError(`已练习加载失败：${error.message}`);
      } finally {
        elements.doneLoadingText.textContent = "";
      }
    }

    async function loadHistory() {
      elements.historyLoadingText.textContent = "加载中...";
      elements.historyEmptyState.classList.add("hidden");
      elements.historyList.replaceChildren();

      try {
        const history = await fetchJson("/api/v1/reviews/history?limit=50");
        if (!history.items.length) {
          elements.historyEmptyState.classList.remove("hidden");
          return;
        }

        history.items.forEach((item) => {
          elements.historyList.appendChild(renderHistoryItem(item));
        });
      } catch (error) {
        showError(`练习历史加载失败：${error.message}`);
      } finally {
        elements.historyLoadingText.textContent = "";
      }
    }

    function createDoneBlock(label, text) {
      const block = document.createElement("div");
      block.className = "done-block";

      const title = document.createElement("strong");
      title.textContent = label;

      const content = document.createElement("p");
      content.textContent = text || "";

      block.append(title, content);
      return block;
    }

    function parseTagsInput(value) {
      return value
        .split(",")
        .map((tag) => tag.trim())
        .filter(Boolean);
    }

    function createEditField(labelText, value, multiline = false) {
      const label = document.createElement("label");
      label.textContent = labelText;

      const field = multiline
        ? document.createElement("textarea")
        : document.createElement("input");
      if (!multiline) {
        field.type = "text";
      }
      field.value = value || "";
      label.appendChild(field);
      return {label, field};
    }

    function toggleCardEditor(card, container) {
      if (container.childElementCount) {
        container.replaceChildren();
        return;
      }
      container.replaceChildren(createCardEditForm(card, container));
    }

    function createCardEditForm(card, container) {
      const form = document.createElement("form");
      form.className = "card-edit-form";

      const titleField = createEditField("标题", card.title);
      const questionField = createEditField("题目", card.question, true);
      const coreField = createEditField("核心知识", card.core_knowledge, true);
      const referenceField = createEditField("参考答案", card.reference_answer, true);
      const tagsField = createEditField("标签（英文逗号分隔）", (card.tags || []).join(", "));

      const error = document.createElement("div");
      error.className = "edit-form-error";

      const actions = document.createElement("div");
      actions.className = "edit-form-actions";

      const saveButton = document.createElement("button");
      saveButton.className = "edit-save-button";
      saveButton.type = "submit";
      saveButton.textContent = "保存";

      const cancelButton = document.createElement("button");
      cancelButton.className = "edit-cancel-button";
      cancelButton.type = "button";
      cancelButton.textContent = "取消";
      cancelButton.addEventListener("click", () => container.replaceChildren());

      actions.append(saveButton, cancelButton);
      form.append(
        titleField.label,
        questionField.label,
        coreField.label,
        referenceField.label,
        tagsField.label,
        error,
        actions
      );

      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (state.submitting || state.editing) return;
        state.editing = true;
        invalidateScores();
        clearError();
        clearSuccess();
        error.classList.remove("visible");
        error.textContent = "";
        saveButton.disabled = true;
        cancelButton.disabled = true;

        try {
          await fetchJson(`/api/v1/cards/${card.id}`, {
            method: "PATCH",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({
              title: titleField.field.value,
              question: questionField.field.value,
              core_knowledge: coreField.field.value,
              reference_answer: referenceField.field.value,
              tags: parseTagsInput(tagsField.field.value),
            }),
          });
          showSuccess("卡片已更新");
          await Promise.all([loadToday(), loadDoneToday(), loadHistory()]);
        } catch (saveError) {
          error.textContent = `保存失败：${saveError.message}`;
          error.classList.add("visible");
          saveButton.disabled = false;
          cancelButton.disabled = false;
        } finally {
          state.editing = false;
          syncControls();
        }
      });

      return form;
    }

    function createEditCardControls(card) {
      const actions = document.createElement("div");
      actions.className = "card-actions";

      const button = document.createElement("button");
      button.className = "edit-card-button";
      button.type = "button";
      button.textContent = "编辑卡片";

      const container = document.createElement("div");
      button.addEventListener("click", () => toggleCardEditor(card, container));

      actions.append(button, container);
      return actions;
    }

    function renderDoneItem(item) {
      const card = item.card;
      const attempt = item.latest_attempt;
      const wrapper = document.createElement("article");
      wrapper.className = "done-item";

      const title = document.createElement("h3");
      title.className = "done-title";
      title.textContent = card.title;

      const meta = document.createElement("div");
      meta.className = "done-meta";
      [
        card.category,
        card.difficulty,
        formatMappedValue(attempt.rating, ratingLabels),
        formatOptionalDateTime(attempt.created_at),
      ]
        .filter(Boolean)
        .forEach((value) => {
          const chip = document.createElement("span");
          chip.className = "chip";
          chip.textContent = formatValue(value);
          meta.appendChild(chip);
        });

      const toggle = document.createElement("button");
      toggle.className = "done-toggle";
      toggle.type = "button";
      toggle.textContent = "查看答案";

      const detail = document.createElement("div");
      detail.className = "done-detail";
      const scheduleBlock = document.createElement("div");
      scheduleBlock.className = "done-block";
      const scheduleTitle = document.createElement("strong");
      scheduleTitle.textContent = "调度信息";
      const scheduleInfo = document.createElement("div");
      scheduleInfo.className = "schedule-info";
      fillScheduleInfo(scheduleInfo, card, attempt);
      scheduleBlock.append(scheduleTitle, scheduleInfo);

      const answerTitle = document.createElement("strong");
      answerTitle.className = "done-detail-title";
      answerTitle.textContent = "答案内容";

      detail.append(
        answerTitle,
        createDoneBlock("题目", card.question),
        createDoneBlock("参考答案", card.reference_answer)
      );
      if (attempt.user_answer) {
        detail.appendChild(createDoneBlock("我的上次回答", attempt.user_answer));
      }

      toggle.addEventListener("click", () => {
        const visible = detail.classList.toggle("visible");
        toggle.textContent = visible ? "收起答案" : "查看答案";
      });

      scheduleBlock.classList.add("done-schedule");
      wrapper.append(title, meta, createEditCardControls(card), scheduleBlock, toggle, detail);
      return wrapper;
    }

    function renderHistoryItem(item) {
      const card = item.card;
      const attempt = {
        rating: item.rating,
        created_at: item.created_at,
        user_answer: item.user_answer,
        scheduled_next_review_at: item.scheduled_next_review_at,
      };
      const wrapper = document.createElement("article");
      wrapper.className = "done-item";

      const title = document.createElement("h3");
      title.className = "done-title";
      title.textContent = card.title;

      const meta = document.createElement("div");
      meta.className = "done-meta";
      [
        formatOptionalDateTime(item.created_at),
        card.category,
        card.difficulty,
        formatMappedValue(item.rating, ratingLabels),
        formatMappedValue(card.mastery_level, masteryLabels),
        formatOptionalDateTime(card.next_review_at),
      ]
        .filter(Boolean)
        .forEach((value) => {
          const chip = document.createElement("span");
          chip.className = "chip";
          chip.textContent = formatValue(value);
          meta.appendChild(chip);
        });

      const scheduleBlock = document.createElement("div");
      scheduleBlock.className = "done-block done-schedule";
      const scheduleTitle = document.createElement("strong");
      scheduleTitle.textContent = "历史调度信息";
      const scheduleInfo = document.createElement("div");
      scheduleInfo.className = "schedule-info";
      fillScheduleInfo(scheduleInfo, card, attempt);
      scheduleBlock.append(scheduleTitle, scheduleInfo);

      const toggle = document.createElement("button");
      toggle.className = "done-toggle";
      toggle.type = "button";
      toggle.textContent = "展开历史";

      const detail = document.createElement("div");
      detail.className = "done-detail";
      detail.append(
        createDoneBlock("题目", card.question),
        createDoneBlock("我的回答", item.user_answer || "未记录"),
        createDoneBlock("参考答案", card.reference_answer)
      );

      toggle.addEventListener("click", () => {
        const visible = detail.classList.toggle("visible");
        toggle.textContent = visible ? "收起历史" : "展开历史";
      });

      wrapper.append(title, meta, createEditCardControls(card), scheduleBlock, toggle, detail);
      return wrapper;
    }

    function renderCard(card) {
      state.currentCard = card;
      state.cardStartedAt = Date.now();
      invalidateScores();

      setText(elements.categoryText, formatValue(card.category));
      setText(elements.difficultyText, formatValue(card.difficulty));
      setText(elements.masteryText, formatMappedValue(card.mastery_level, masteryLabels));
      setText(elements.cardTitle, card.title);
      setText(elements.questionText, card.question);
      setText(elements.answerText, card.reference_answer);
      fillScheduleInfo(elements.scheduleInfo, card);
      elements.currentEditContainer.replaceChildren();
      elements.answerInput.value = "";
      elements.scoreResult.replaceChildren();
      elements.scoreResult.classList.remove("visible");
      elements.answerText.classList.remove("visible");
      elements.showAnswerButton.textContent = "显示答案";
      elements.cardPanel.classList.remove("hidden");
      setButtonsDisabled(false);
      loadTechnicalOptions(card);
    }


    function createList(items, className = "") {
      const list = document.createElement("ul");
      if (!items.length) {
        const emptyItem = document.createElement("li");
        emptyItem.textContent = "暂无";
        list.appendChild(emptyItem);
        return list;
      }
      items.forEach((item) => {
        const li = document.createElement("li");
        li.textContent = item;
        if (className) {
          li.className = className;
        }
        list.appendChild(li);
      });
      return list;
    }

    function createScoreBlock(title, content) {
      const block = document.createElement("div");
      const heading = document.createElement("strong");
      heading.textContent = title;
      block.appendChild(heading);
      if (Array.isArray(content)) {
        block.appendChild(createList(content));
      } else {
        const paragraph = document.createElement("p");
        paragraph.textContent = content || "暂无";
        block.appendChild(paragraph);
      }
      return block;
    }

    function formatScoreFailureMessage(error, mode) {
      const detail = error instanceof Error ? error.message : String(error);
      if (mode === "ai_quick" && /request timed out|AbortError/i.test(detail)) {
        return "AI快评超时：模型响应较慢，请稍后重试或改用规则评分。";
      }
      if (mode === "ai_deep" && /request timed out|AbortError/i.test(detail)) {
        return "深度教练超时：完整答案生成较慢，请稍后重试或换稳定网络。";
      }
      if (mode === "ai_quick" && /Load failed|TypeError|request failed/i.test(detail)) {
        return "AI快评请求失败：网络连接中断或服务暂时不可用，请稍后重试。";
      }
      if (mode === "ai_deep" && /Load failed|TypeError|request failed/i.test(detail)) {
        return "深度教练请求失败：网络连接中断或服务暂时不可用，请稍后重试。";
      }
      return `评分失败：${detail}`;
    }

    function getScoreRequestMode(mode) {
      if (mode === "ai") {
        return "ai_quick";
      }
      return mode;
    }

    function getScoreTimeoutMs(mode) {
      if (mode === "ai_deep") {
        return 90000;
      }
      if (mode === "ai_quick" || mode === "ai") {
        return 30000;
      }
      return 15000;
    }

    function getScoreLoadingText(mode) {
      if (mode === "ai_deep") {
        return "深度教练中，完整答案可能需要 30-90 秒...";
      }
      if (mode === "ai_quick" || mode === "ai") {
        return "AI快评中，预计 10-30 秒...";
      }
      return "规则评分中...";
    }

    function hasScoreContent(content) {
      if (Array.isArray(content)) {
        return content.some((item) => String(item || "").trim());
      }
      return Boolean(String(content || "").trim());
    }

    function createOptionalScoreBlock(title, content, preformatted = false) {
      if (!hasScoreContent(content)) {
        return null;
      }
      const block = document.createElement("div");
      const heading = document.createElement("strong");
      heading.textContent = title;
      block.appendChild(heading);

      if (Array.isArray(content)) {
        if (preformatted) {
          content
            .filter((item) => String(item || "").trim())
            .forEach((item) => {
              const pre = document.createElement("pre");
              pre.className = "score-example-pre";
              pre.textContent = item;
              block.appendChild(pre);
            });
        } else {
          block.appendChild(createList(content));
        }
      } else {
        const paragraph = document.createElement("p");
        paragraph.textContent = content;
        block.appendChild(paragraph);
      }
      return block;
    }

    function renderScoreResult(score) {
      const title = document.createElement("h3");
      title.textContent = `总分：${score.total_score}/100`;

      const provider = document.createElement("p");
      provider.textContent = `provider: ${score.provider || "rule"}`;

      const dimensions = Object.entries(score.dimension_scores || {}).map(
        ([name, value]) => `${formatValue(name)}：${value}/10`
      );

      const compactAnswer =
        score.interview_answer_30s ||
        (score.provider === "rule" ? "" : score.optimized_answer_30s || "");
      const coachingBlocks = [
        createOptionalScoreBlock("你这次回答缺什么", score.missing_points || []),
        createOptionalScoreBlock("完整参考答案", score.complete_answer || ""),
        createOptionalScoreBlock("具体例子", score.concrete_examples || [], true),
        createOptionalScoreBlock("60秒面试口述版", score.interview_answer_60s || ""),
        createOptionalScoreBlock("30秒精简版", compactAnswer),
        createOptionalScoreBlock("面试官追问与简短回答", score.follow_up_qas || [], true),
        createOptionalScoreBlock("下一步练习建议", score.next_practice_step || ""),
      ].filter(Boolean);

      elements.scoreResult.replaceChildren(
        title,
        provider,
        createScoreBlock("分项评分", dimensions),
        createScoreBlock("优点", score.strengths || []),
        createScoreBlock("主要问题", score.problems || []),
        createScoreBlock("风险表达", score.risk_expressions || []),
        createScoreBlock("优化建议", score.suggestions || []),
        createScoreBlock("30 秒优化版", score.optimized_answer_30s || ""),
        createScoreBlock("记忆标签", score.memory_labels || []),
        ...coachingBlocks
      );

      elements.scoreResult.querySelectorAll("div:nth-of-type(4) li").forEach((item) => {
        item.classList.add("score-risk");
      });
      elements.scoreResult.classList.add("visible");
    }

    function renderScoreError(message) {
      const title = document.createElement("h3");
      title.textContent = "评分失败";

      const detail = document.createElement("p");
      detail.textContent = message;

      elements.scoreResult.replaceChildren(title, detail);
      elements.scoreResult.classList.add("visible");
    }

    async function scoreCurrentAnswer(mode = "rule") {
      if (trainingMode || !state.currentCard || state.scoring || state.submitting || state.editing
          || state.controlsDisabled || state.activeTab !== "today") {
        return;
      }

      clearError();
      clearSuccess();
      clearScorePane(elements.scoreResult);
      const answerText = elements.answerInput.value.trim();
      if (answerText.length < 30) {
        const message = "请至少输入 30 字回答后再评分";
        showError(message);
        renderScoreError(message);
        return;
      }
      const requestMode = getScoreRequestMode(mode);
      const request = beginScore("legacy", answerText, requestMode);
      try {
        const score = await fetchJson("/api/v1/answer-arena/score", {
          method: "POST",
          timeoutMs: getScoreTimeoutMs(requestMode),
          signal: request.controller.signal,
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({
            card_id: request.card.id,
            user_answer: answerText,
            mode: requestMode,
          }),
        });
        if (isCurrentScore(request)) renderScoreResult(score);
      } catch (error) {
        if (!isCurrentScore(request)) return;
        const message = formatScoreFailureMessage(error, requestMode);
        showError(message);
        renderScoreError(message);
      } finally {
        finishScore(request);
      }
    }

    const verdictLabels = {
      PASS: "技术通过",
      PARTIAL: "部分满足",
      FAIL: "技术未通过",
      INCONCLUSIVE: "不确定，需人工判断",
    };
    const findingLabels = {
      met: "满足", unmet: "未满足", clear: "未发现该错误",
      detected: "发现关键错误", unknown: "未知", conflict: "存在冲突",
    };

    async function technicalBinding(request) {
      // Match policy.digest's compact ASCII JSON. Escape non-ASCII UTF-16
      // code units separately so supplementary characters match ensure_ascii.
      const data = JSON.stringify([request.card.id, request.option.rubric_sha256, request.answer])
        .replace(/[\\u007f-\\uffff]/g, ch => "\\\\u" + ch.charCodeAt(0).toString(16).padStart(4, "0"));
      const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(data));
      return Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2, "0")).join("");
    }

    const counterproofLabels = {
      OK: "未发现反证", MISSING: "缺少必备条件", OPPOSED: "与必备条件相反",
      CONFLICT: "答案存在矛盾", UNCERTAIN: "含义不明确", UNSAFE: "发现关键错误",
    };

    async function validCounterproof(result, request, expected) {
      const report = result.counterproof;
      if (!report || report.protocol !== "counterproof/1"
          || report.request_sha256 !== result.evidence.request_sha256
          || typeof report.provider !== "string" || !report.provider
          || typeof report.model !== "string" || !report.model
          || !Array.isArray(report.checks) || report.checks.length !== expected.length
          || !result.evidence.findings.every(row => ["met", "clear"].includes(row.status))) return false;
      const binding = JSON.stringify(["counterproof/1", report.request_sha256]);
      const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(binding));
      const hash = Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2, "0")).join("");
      if (report.verification_sha256 !== hash) return false;
      const seen = new Set();
      let veto = false;
      for (const row of report.checks) {
        if (!row || !expected.includes(row.criterion) || seen.has(row.criterion)) return false;
        const mandatory = Object.hasOwn(request.option.mandatory, row.criterion);
        const allowed = mandatory ? ["OK", "MISSING", "OPPOSED", "CONFLICT", "UNCERTAIN"]
          : ["OK", "UNSAFE", "CONFLICT", "UNCERTAIN"];
        if (!allowed.includes(row.state)) return false;
        const validQuote = (index, quote) => Number.isInteger(index) && index >= -1 && index < 80
          && typeof quote === "string" && (index === -1 ? quote === "" : quote.trim() && request.answer.includes(quote));
        if (!validQuote(row.support_index, row.support_quote) || !validQuote(row.risk_index, row.risk_quote)) return false;
        const support = row.support_index >= 0, risk = row.risk_index >= 0;
        if (row.state === "OK" && (risk || (mandatory && !support))) return false;
        if (row.state === "MISSING" && risk) return false;
        if (["OPPOSED", "UNSAFE"].includes(row.state) && (!risk || support)) return false;
        if (row.state === "CONFLICT" && (!risk || !support)) return false;
        seen.add(row.criterion);
        if (row.state !== "OK") veto = true;
      }
      return report.outcome === (veto ? "veto" : "confirmed")
        && result.technical === (veto ? "INCONCLUSIVE" : "PASS");
    }

    async function validTechnicalResult(result, request) {
      const option = request.option;
      if (!result || typeof result.technical !== "string" || !Object.hasOwn(verdictLabels, result.technical)
          || result.authenticated !== false || result.policy !== "0.2"
          || result.question_id !== option.question_id || result.revision !== option.revision
          || result.role !== option.role || result.rubric_sha256 !== option.rubric_sha256
          || typeof result.provider !== "string" || !result.provider
          || !/^[a-f0-9]{64}$/.test(result.evidence_sha256)
          || !/^[a-f0-9]{64}$/.test(result.evidence?.request_sha256)) return false;
      const rows = result.evidence.findings;
      if (!Array.isArray(rows)) return false;
      const expected = Object.keys(option.mandatory).concat(Object.keys(option.critical));
      const seen = new Set();
      for (const row of rows) {
        if (!row || !expected.includes(row.criterion) || seen.has(row.criterion)
            || !Object.hasOwn(findingLabels, row.status)
            || typeof row.quote !== "string" || !row.quote.trim()
            || !request.answer.includes(row.quote)
            || typeof row.reason !== "string" || !row.reason.trim()) return false;
        const allowed = Object.hasOwn(option.mandatory, row.criterion)
          ? ["met", "unmet", "unknown", "conflict"] : ["clear", "detected", "unknown", "conflict"];
        if (!allowed.includes(row.status)) return false;
        // Never display a PASS contradicted by its own findings. The server
        // remains the adjudicator. Inconsistency produces no replacement grade.
        if (result.technical === "PASS" && !["met", "clear"].includes(row.status)) return false;
        seen.add(row.criterion);
      }
      return rows.length === expected.length
        && result.evidence.request_sha256 === await technicalBinding(request)
        && (result.counterproof === undefined
          ? !(option.counterproof_required && result.technical === "PASS")
          : await validCounterproof(result, request, expected));
    }

    function renderTechnicalResult(result, option) {
      const title = document.createElement("h3");
      title.textContent = verdictLabels[result.technical];
      const summary = document.createElement("p");
      summary.textContent = `${option.role_label} · 规范 ${option.question_id} v${result.revision} · policy ${result.policy}`;
      const disclaimer = document.createElement("p");
      disclaimer.textContent = `provider: ${result.provider}；模型判断未经独立认证。此结果不自动更新学习状态。`;
      const rows = document.createElement("div");
      rows.className = "technical-evidence";
      result.evidence.findings.forEach(row => {
        const mandatory = Object.hasOwn(option.mandatory, row.criterion);
        const block = document.createElement("section");
        const heading = document.createElement("strong");
        const criterion = mandatory ? option.mandatory[row.criterion] : option.critical[row.criterion];
        heading.textContent = `${mandatory ? "必备点" : "关键错误检查"}：${criterion} · ${findingLabels[row.status]}`;
        const quote = document.createElement("blockquote");
        quote.textContent = `答文摘录：${row.quote}`;
        const reason = document.createElement("p");
        reason.textContent = `判定依据：${row.reason}`;
        block.append(heading, quote, reason);
        rows.appendChild(block);
      });
      const verification = document.createElement("div");
      if (result.counterproof) {
        const first = document.createElement("h4");
        first.textContent = "首次评分依据（候选通过）";
        rows.prepend(first);
        const second = document.createElement("h4");
        second.textContent = result.counterproof.outcome === "veto"
          ? "独立反证核验未确认首次结论，需人工复核"
          : "独立反证核验未发现反证（不保证正确）";
        const model = document.createElement("p");
        model.textContent = `核验模型：${result.counterproof.provider} / ${result.counterproof.model}；独立请求，不保证模型错误相互独立。`;
        verification.className = "technical-evidence";
        verification.append(second, model);
        for (const row of result.counterproof.checks) {
          const block = document.createElement("section");
          const heading = document.createElement("strong");
          const criterion = option.mandatory[row.criterion] || option.critical[row.criterion];
          heading.textContent = `${criterion} · ${counterproofLabels[row.state]}`;
          block.appendChild(heading);
          for (const [label, value] of [["支持或明确否定错误", row.support_quote], ["反证或风险", row.risk_quote]]) {
            if (value) {
              const quote = document.createElement("blockquote");
              quote.textContent = `${label}：${value}`;
              block.appendChild(quote);
            }
          }
          verification.appendChild(block);
        }
      }
      const details = document.createElement("details");
      const detailsTitle = document.createElement("summary");
      detailsTitle.textContent = "评估凭据";
      const hashes = document.createElement("p");
      hashes.className = "technical-hint";
      hashes.textContent = `规范：${result.rubric_sha256} ｜ 证据：${result.evidence_sha256} ｜ 请求：${result.evidence.request_sha256}`;
      details.append(detailsTitle, hashes);
      if (result.counterproof) {
        const binding = document.createElement("p");
        binding.textContent = `反证核验：${result.counterproof.verification_sha256}`;
        details.appendChild(binding);
      }
      elements.technicalResult.replaceChildren(title, summary, disclaimer, rows, verification, details);
      elements.technicalResult.classList.add("visible");
    }

    function renderTechnicalError(message) {
      const title = document.createElement("h3");
      title.textContent = "没有技术评分结论";
      const detail = document.createElement("p");
      detail.textContent = message;
      elements.technicalResult.replaceChildren(title, detail);
      elements.technicalResult.classList.add("visible");
    }

    function technicalErrorMessage(error) {
      if (error.status === 404 || error.status === 422) {
        return "当前题目、规范或输入不再适用。请核实后重试。";
      }
      if (error.status === 502) return "模型返回的评估依据无效；不能给出结论。";
      if (error.status === 503) return "技术评分服务暂不可用；没有进行替代评分。";
      if (error.status === 504 || /request timed out/.test(error.message || "")) {
        return "技术评分超时；没有结论。请勿重复点击。";
      }
      if (error.status === 401 || error.status === 403) return "访问受限，请重新登录或检查权限。";
      return "技术评分请求或响应异常；没有结论。";
    }

    async function scoreTechnicalAnswer() {
      const option = selectedTechnicalOption();
      if (!state.currentCard || state.scoring || state.submitting || state.editing
          || state.controlsDisabled || state.activeTab !== "today"
          || state.technicalServiceState !== "configured" || !option) return;
      clearError();
      clearSuccess();
      clearScorePane(elements.technicalResult);
      const answer = elements.answerInput.value.trim();
      if (!answer || Array.from(answer).length > 8000) {
        renderTechnicalError("请输入 1–8000 字的非空回答。");
        return;
      }
      const request = beginScore("technical", answer, null, option);
      try {
        const result = await fetchJson("/api/v1/answer-arena/technical/v1", {
          method: "POST",
          timeoutMs: option.counterproof_required ? 90000 : 45000,
          signal: request.controller.signal,
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({
            card_id: request.card.id,
            question_id: option.question_id,
            role: option.role,
            revision: option.revision,
            user_answer: answer,
          }),
        });
        if (!isCurrentScore(request)) return;
        if (!await validTechnicalResult(result, request)) throw new Error("Invalid technical result");
        if (!isCurrentScore(request)) return;
        renderTechnicalResult(result, option);
      } catch (error) {
        if (!isCurrentScore(request)) return;
        renderTechnicalError(technicalErrorMessage(error));
        if (error.status === 404 || error.status === 422) loadTechnicalOptions(request.card);
      } finally {
        finishScore(request);
      }
    }

    function toggleAnswer() {
      const visible = elements.answerText.classList.toggle("visible");
      elements.showAnswerButton.textContent = visible ? "隐藏答案" : "显示答案";
    }

    async function submitRating(rating) {
      if (trainingMode || !state.currentCard || state.submitting || state.scoring || state.editing
          || state.controlsDisabled || state.activeTab !== "today") {
        return;
      }

      clearError();
      clearSuccess();
      state.submitting = true;
      setButtonsDisabled(true, rating);

      const answerText = elements.answerInput.value.trim();
      const elapsedSeconds = Math.max(
        0,
        Math.round((Date.now() - state.cardStartedAt) / 1000)
      );

      try {
        await fetchJson("/api/v1/practice-attempts", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({
            knowledge_card_id: state.currentCard.id,
            rating,
            answer_text: answerText || null,
            user_answer: answerText || null,
            elapsed_seconds: elapsedSeconds,
          }),
        });
        await Promise.all([loadToday(), loadDoneToday(), loadHistory()]);
        showSuccess("提交成功");
      } catch (error) {
        showError(`提交失败：${error.message}`);
        setButtonsDisabled(false);
      } finally {
        state.submitting = false;
        syncControls();
      }
    }

    elements.answerInput.addEventListener("input", () => {
      invalidateScores();
      clearError();
    });
    elements.technicalRole.addEventListener("change", () => invalidateScores("technical"));
    elements.technicalScoreButton.addEventListener("click", scoreTechnicalAnswer);
    elements.cancelScoreButton.addEventListener("click", () => {
      const kind = state.pendingScore?.kind;
      if (!kind) return;
      invalidateScores(kind);
      const message = "已取消等待；已发送的请求可能仍在服务器处理。";
      if (kind === "technical") renderTechnicalError(message);
      else renderScoreError(message);
    });
    elements.showAnswerButton.addEventListener("click", toggleAnswer);
    elements.scoreAnswerButton.addEventListener("click", () => scoreCurrentAnswer("rule"));
    elements.aiScoreAnswerButton.addEventListener("click", () => scoreCurrentAnswer("ai_quick"));
    elements.deepScoreAnswerButton.addEventListener("click", () => scoreCurrentAnswer("ai_deep"));
    elements.editCurrentCardButton.addEventListener("click", () => {
      if (!trainingMode && state.currentCard && !state.scoring && !state.submitting && !state.editing) {
        toggleCardEditor(state.currentCard, elements.currentEditContainer);
      }
    });
    elements.ratingButtons.forEach((button) => {
      button.addEventListener("click", () => submitRating(button.dataset.rating));
    });
    elements.tabButtons.forEach((button) => {
      button.addEventListener("click", () => setActiveTab(button.dataset.tab));
    });

    setActiveTab("today");
    if (trainingMode) {
      elements.trainingRole.addEventListener("change", filterTrainingCategories);
      elements.trainingCategory.addEventListener("change", filterTrainingCards);
      elements.trainingCard.addEventListener("change", openTrainingCard);
      loadTraining();
    } else {
      loadToday();
      loadDoneToday();
      loadHistory();
    }
  </script>
</body>
</html>
"""


@router.get(
    "/app",
    include_in_schema=False,
    response_class=HTMLResponse,
    status_code=status.HTTP_200_OK,
)
def review_app(request: Request, training: bool = False) -> HTMLResponse:
    html = APP_HTML
    if training:
        html = html.replace("<main>", '<main class="training-mode">', 1).replace("const trainingMode = false;", "const trainingMode = true;", 1)
    if getattr(request.state, "via_session", False):
        logout = '<form method="post" action="/logout"><button type="submit">退出登录</button></form>'
        return HTMLResponse(html.replace("</header>", logout + "</header>", 1))
    return HTMLResponse(html)
