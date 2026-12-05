(() => {
  const CATEGORY_ORDER = ["document", "image", "music", "tts", "video", "other"];
  let catalog = null;
  let activeCategory = "document";

  const el = {
    syncStatusBadge: document.getElementById("syncStatusBadge"),
    generatedAt: document.getElementById("generatedAt"),
    totalModels: document.getElementById("totalModels"),
    uninitializedBanner: document.getElementById("uninitializedBanner"),
    githubActionLinks: document.getElementById("githubActionLinks"),
    summaryGrid: document.getElementById("summaryGrid"),
    endpointsGrid: document.getElementById("endpointsGrid"),
    categoryTabs: document.getElementById("categoryTabs"),
    searchInput: document.getElementById("searchInput"),
    stabilityFilter: document.getElementById("stabilityFilter"),
    categoryInfoBar: document.getElementById("categoryInfoBar"),
    modelsContainer: document.getElementById("modelsContainer"),
  };

  function escapeHtml(text) {
    return String(text ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function detectRepoSlug(data) {
    if (data?.source?.repository) {
      return data.source.repository;
    }
    const host = window.location.hostname;
    const pathParts = window.location.pathname.split("/").filter(Boolean);
    if (host.endsWith(".github.io") && pathParts.length >= 1) {
      const owner = host.replace(/\.github\.io$/, "");
      return `${owner}/${pathParts[0]}`;
    }
    return null;
  }

  function formatDate(isoStr) {
    if (!isoStr) return "-";
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return isoStr;
    return d.toLocaleString("ko-KR", { dateStyle: "medium", timeStyle: "short" });
  }

  function formatTokens(val) {
    if (val === null || val === undefined) return "-";
    return Number(val).toLocaleString("ko-KR");
  }

  function modeBadge(mode) {
    if (mode === "manual") {
      return '<span class="badge badge-manual">수동 지정</span>';
    }
    if (mode === "auto_fallback") {
      return '<span class="badge badge-fallback">자동 대체</span>';
    }
    return '<span class="badge badge-auto">자동 추천</span>';
  }

  function stabilityBadge(stability) {
    if (stability === "experimental") {
      return '<span class="badge badge-experimental">Experimental</span>';
    }
    if (stability === "preview") {
      return '<span class="badge badge-preview">Preview</span>';
    }
    return '<span class="badge badge-stable">Stable</span>';
  }

  async function copyText(text, button) {
    try {
      await navigator.clipboard.writeText(text);
      const prev = button.textContent;
      button.textContent = "복사됨!";
      setTimeout(() => {
        button.textContent = prev;
      }, 1300);
    } catch {
      window.prompt("아래 값을 복사하세요:", text);
    }
  }

  function renderGitHubLinks(repoSlug) {
    if (!repoSlug) {
      el.githubActionLinks.innerHTML =
        '<span class="muted">GitHub 저장소에 배포되면 추천 모델 변경 링크가 자동으로 표시됩니다.</span>';
      return;
    }
    const base = `https://github.com/${repoSlug}`;
    const links = [
      {
        label: "추천 모델 변경 (Actions)",
        href: `${base}/actions/workflows/set-recommendation.yml`,
        primary: true,
      },
      {
        label: "recommendations.json 직접 편집",
        href: `${base}/edit/main/config/recommendations.json`,
        primary: false,
      },
      {
        label: "지금 동기화 실행",
        href: `${base}/actions/workflows/sync-models.yml`,
        primary: false,
      },
      {
        label: "GitHub 저장소 열기",
        href: base,
        primary: false,
      },
    ];
    el.githubActionLinks.innerHTML = links
      .map(
        (item) =>
          `<a class="btn ${item.primary ? "btn-primary" : ""}" href="${escapeHtml(item.href)}" target="_blank" rel="noopener noreferrer">${escapeHtml(item.label)}</a>`
      )
      .join("");
  }

  function renderSummaryCards(data) {
    const primary = data?.summary?.primaryCategories || ["document", "image", "music", "tts", "video"];
    el.summaryGrid.innerHTML = primary
      .map((catId) => {
        const entry = data.categories?.[catId];
        if (!entry) return "";
        const rec = entry.recommendation || {};
        const activeModel = rec.activeModel || "모델 없음";
        const newerBadge = rec.newerAutoModelAvailable
          ? `<div class="notice-line">새 자동 추천 후보: <code>${escapeHtml(rec.autoRecommendedModel)}</code></div>`
          : "";
        const warningLine = rec.warning
          ? `<div class="notice-line">${escapeHtml(rec.warning)}</div>`
          : "";
        return `
          <div class="summary-card" data-cat="${escapeHtml(catId)}">
            <div class="summary-card-top">
              <span class="summary-card-title">${escapeHtml(entry.label)}</span>
              ${modeBadge(rec.mode)}
            </div>
            <div class="summary-model">${escapeHtml(activeModel)}</div>
            <div class="muted">${(entry.models || []).length}개 모델</div>
            ${newerBadge}
            ${warningLine}
          </div>
        `;
      })
      .join("");

    el.summaryGrid.querySelectorAll(".summary-card").forEach((card) => {
      card.addEventListener("click", () => {
        activeCategory = card.dataset.cat;
        renderTabs();
        renderModels();
      });
    });
  }

  function renderEndpoints() {
    const baseUrl = new URL("./", window.location.href).href.replace(/\/$/, "");
    const endpoints = [
      { label: "전체 카탈로그 (models.json)", path: "models.json" },
      { label: "용도별 추천 모델 요약 (recommended.json)", path: "recommended.json" },
      { label: "문서 작성 (document.json)", path: "categories/document.json" },
      { label: "이미지 제작 (image.json)", path: "categories/image.json" },
      { label: "음악 제작 (music.json)", path: "categories/music.json" },
      { label: "음성(TTS) 제작 (tts.json)", path: "categories/tts.json" },
      { label: "동영상 제작 (video.json)", path: "categories/video.json" },
    ];

    el.endpointsGrid.innerHTML = endpoints
      .map((ep) => {
        const fullUrl = `${baseUrl}/${ep.path}`;
        return `
          <div class="endpoint-card">
            <div class="endpoint-label">${escapeHtml(ep.label)}</div>
            <div class="endpoint-url">${escapeHtml(fullUrl)}</div>
            <div class="endpoint-actions">
              <button class="btn btn-sm copy-url-btn" data-url="${escapeHtml(fullUrl)}" type="button">URL 복사</button>
              <a class="btn btn-sm" href="./${escapeHtml(ep.path)}" target="_blank" rel="noopener noreferrer">JSON 열기</a>
            </div>
          </div>
        `;
      })
      .join("");

    el.endpointsGrid.querySelectorAll(".copy-url-btn").forEach((btn) => {
      btn.addEventListener("click", () => copyText(btn.dataset.url, btn));
    });
  }

  function renderTabs() {
    if (!catalog) return;
    el.categoryTabs.innerHTML = CATEGORY_ORDER.filter((catId) => catalog.categories?.[catId])
      .map((catId) => {
        const entry = catalog.categories[catId];
        const count = (entry.models || []).length;
        const isActive = catId === activeCategory;
        return `
          <button
            type="button"
            class="tab-btn ${isActive ? "active" : ""}"
            role="tab"
            aria-selected="${isActive ? "true" : "false"}"
            data-cat="${escapeHtml(catId)}"
          >
            ${escapeHtml(entry.label)} (${count})
          </button>
        `;
      })
      .join("");

    el.categoryTabs.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeCategory = btn.dataset.cat;
        renderTabs();
        renderModels();
      });
    });
  }

  function renderModels() {
    if (!catalog) return;
    const entry = catalog.categories?.[activeCategory];
    if (!entry) return;

    const rec = entry.recommendation || {};
    const recNote = rec.note ? ` &middot; 메모: ${escapeHtml(rec.note)}` : "";
    const autoCandidate = rec.autoRecommendedModel
      ? ` &middot; 자동 최우선 모델: <code>${escapeHtml(rec.autoRecommendedModel)}</code>`
      : "";
    el.categoryInfoBar.innerHTML = `
      <strong>${escapeHtml(entry.label)}</strong> (${escapeHtml(entry.labelEn)}) &mdash;
      ${escapeHtml(entry.description)}
      ${autoCandidate}${recNote}
    `;

    const query = el.searchInput.value.trim().toLowerCase();
    const stability = el.stabilityFilter.value;

    const filtered = (entry.models || []).filter((m) => {
      if (stability !== "all" && m.stability !== stability) return false;
      if (!query) return true;
      return (
        m.id.toLowerCase().includes(query) ||
        (m.displayName || "").toLowerCase().includes(query) ||
        (m.description || "").toLowerCase().includes(query)
      );
    });

    if (filtered.length === 0) {
      el.modelsContainer.innerHTML = '<div class="empty-state">조건에 해당하는 모델이 없습니다.</div>';
      return;
    }

    el.modelsContainer.innerHTML = filtered
      .map((m) => {
        const recBadge = m.isRecommended
          ? `<span class="badge badge-recommended">${m.recommendationSource === "manual" ? "추천 (수동 지정)" : "추천 (자동)"}</span>`
          : "";
        const methods = (m.supportedGenerationMethods || [])
          .map((method) => `<span class="method-pill">${escapeHtml(method)}</span>`)
          .join("");
        return `
          <article class="model-card ${m.isRecommended ? "is-recommended" : ""}">
            <div class="model-header">
              <h3 class="model-title">${escapeHtml(m.displayName)}</h3>
              <div class="model-badges">
                ${recBadge}
                ${stabilityBadge(m.stability)}
              </div>
            </div>
            <div class="model-id-row">
              <code>${escapeHtml(m.id)}</code>
              <button class="btn btn-sm copy-id-btn" data-id="${escapeHtml(m.id)}" type="button">ID 복사</button>
            </div>
            <p class="model-desc">${escapeHtml(m.description || "설명 없음")}</p>
            <div class="model-meta">
              <span>자동 순위: #${escapeHtml(m.autoRank ?? "-")}</span>
              <span>버전: ${escapeHtml(m.version || "-")}</span>
              <span>입력 토큰: ${formatTokens(m.inputTokenLimit)}</span>
              <span>출력 토큰: ${formatTokens(m.outputTokenLimit)}</span>
            </div>
            <div class="methods-list">${methods}</div>
          </article>
        `;
      })
      .join("");

    el.modelsContainer.querySelectorAll(".copy-id-btn").forEach((btn) => {
      btn.addEventListener("click", () => copyText(btn.dataset.id, btn));
    });
  }

  async function loadCatalog() {
    const candidates = ["./models.json", "./data/models.json", "../data/models.json"];
    for (const url of candidates) {
      try {
        const res = await fetch(url, { cache: "no-store" });
        if (res.ok) {
          return await res.json();
        }
      } catch {
        // try next fallback path
      }
    }
    throw new Error("models.json 파일을 불러오지 못했습니다.");
  }

  async function init() {
    try {
      catalog = await loadCatalog();
      const isSynced = catalog.syncStatus === "synced";
      el.syncStatusBadge.textContent = isSynced ? "실시간 동기화 완료" : "초기화 필요 (미동기화)";
      el.generatedAt.textContent = formatDate(catalog.generatedAt);
      el.totalModels.textContent = `${catalog.source?.totalFetchedModels ?? 0}개`;

      if (!isSynced) {
        el.uninitializedBanner.classList.remove("hidden");
      }

      renderGitHubLinks(detectRepoSlug(catalog));
      renderSummaryCards(catalog);
      renderEndpoints();
      renderTabs();
      renderModels();
    } catch (err) {
      el.syncStatusBadge.textContent = "로드 오류";
      el.modelsContainer.innerHTML = `<div class="empty-state">${escapeHtml(err.message)}</div>`;
    }
  }

  el.searchInput.addEventListener("input", renderModels);
  el.stabilityFilter.addEventListener("change", renderModels);

  init();
})();

