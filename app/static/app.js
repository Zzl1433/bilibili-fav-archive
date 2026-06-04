const state = {
  favorites: [],
  videos: [],
  favoriteId: null,
  query: "",
};

const statusText = document.querySelector("#statusText");
const syncBtn = document.querySelector("#syncBtn");
const favoriteList = document.querySelector("#favoriteList");
const videoGrid = document.querySelector("#videoGrid");
const videoCount = document.querySelector("#videoCount");
const activeFilter = document.querySelector("#activeFilter");
const searchInput = document.querySelector("#searchInput");
const detailDialog = document.querySelector("#detailDialog");
const detailContent = document.querySelector("#detailContent");

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function formatSeconds(value) {
  const seconds = Number(value || 0);
  const minutes = Math.floor(seconds / 60);
  const rest = seconds % 60;
  return `${minutes}:${String(rest).padStart(2, "0")}`;
}

function formatTime(value) {
  if (!value) return "未知时间";
  const date = new Date(Number(value) * 1000);
  if (Number.isNaN(date.getTime())) return "未知时间";
  return date.toLocaleString("zh-CN", { hour12: false });
}

async function api(path, options) {
  const response = await fetch(path, options);
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || response.statusText);
  }
  return response.json();
}

async function loadStatus() {
  const status = await api("/api/status");
  const configured = status.cookie_configured && status.user_id_configured;
  const nextRun = status.scheduler.next_run ? new Date(status.scheduler.next_run).toLocaleString("zh-CN", { hour12: false }) : "等待中";
  statusText.textContent = configured
    ? `定时同步已启动，每 ${status.scheduler.interval_minutes} 分钟执行一次。下次：${nextRun}`
    : "请先复制 config.example.yaml 为 config.yaml，并填入 B站 Cookie 和 UID。";
}

async function loadFavorites() {
  state.favorites = await api("/api/favorites");
  renderFavorites();
}

async function loadVideos() {
  const params = new URLSearchParams({ limit: "200" });
  if (state.favoriteId) params.set("favorite_id", state.favoriteId);
  if (state.query) params.set("q", state.query);
  state.videos = await api(`/api/videos?${params.toString()}`);
  renderVideos();
}

function renderFavorites() {
  const allActive = state.favoriteId === null ? "active" : "";
  const items = [
    `<button class="favoriteItem ${allActive}" data-id=""><span>全部收藏夹</span><span class="count">${state.favorites.length}</span></button>`,
    ...state.favorites.map((favorite) => {
      const active = String(state.favoriteId) === String(favorite.id) ? "active" : "";
      return `<button class="favoriteItem ${active}" data-id="${favorite.id}"><span>${escapeHtml(favorite.title)}</span><span class="count">${favorite.saved_count}</span></button>`;
    }),
  ];
  favoriteList.innerHTML = items.join("");
}

function renderVideos() {
  videoCount.textContent = `${state.videos.length} 个视频`;
  const favorite = state.favorites.find((item) => String(item.id) === String(state.favoriteId));
  activeFilter.textContent = favorite ? favorite.title : "全部收藏夹";

  if (!state.videos.length) {
    videoGrid.innerHTML = `<div class="empty">还没有本地归档的视频。配置 Cookie 后点击立即同步。</div>`;
    return;
  }

  videoGrid.innerHTML = state.videos.map((video) => {
    const badgeClass = video.download_status === "done" ? "done" : video.download_status === "failed" ? "failed" : "";
    const cover = video.cover_src || "";
    return `
      <article class="card" data-bvid="${escapeHtml(video.bvid)}">
        <img class="cover" src="${escapeHtml(cover)}" alt="" loading="lazy" />
        <div class="cardBody">
          <h2>${escapeHtml(video.title)}</h2>
          <div class="meta">
            <span>${escapeHtml(video.owner_name || "未知UP主")} · ${formatSeconds(video.duration)}</span>
            <span class="badge ${badgeClass}">${escapeHtml(video.download_status)}</span>
          </div>
        </div>
      </article>`;
  }).join("");
}

async function openDetail(bvid) {
  const video = await api(`/api/videos/${encodeURIComponent(bvid)}`);
  const media = video.video_src
    ? `<video class="detailVideo" src="${escapeHtml(video.video_src)}" controls></video>`
    : `<img class="detailCover" src="${escapeHtml(video.cover_src || "")}" alt="" />`;
  detailContent.innerHTML = `
    ${media}
    <h2>${escapeHtml(video.title)}</h2>
    <p>${escapeHtml(video.owner_name || "未知UP主")} · 收藏于 ${formatTime(video.fav_time)}</p>
    <p>${escapeHtml(video.intro || "暂无简介")}</p>
    <p>收藏夹：${escapeHtml(video.favorite_title || "未知")}</p>
    <p>下载状态：${escapeHtml(video.download_status)}${video.download_error ? ` · ${escapeHtml(video.download_error)}` : ""}</p>
  `;
  detailDialog.showModal();
}

favoriteList.addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-id]");
  if (!button) return;
  state.favoriteId = button.dataset.id || null;
  renderFavorites();
  await loadVideos();
});

videoGrid.addEventListener("click", (event) => {
  const card = event.target.closest(".card[data-bvid]");
  if (card) openDetail(card.dataset.bvid);
});

searchInput.addEventListener("input", async (event) => {
  state.query = event.target.value.trim();
  await loadVideos();
});

syncBtn.addEventListener("click", async () => {
  syncBtn.disabled = true;
  syncBtn.textContent = "同步中...";
  try {
    const result = await api("/api/sync", { method: "POST" });
    statusText.textContent = `同步完成：${result.favorites} 个收藏夹，${result.videos} 个视频，下载 ${result.downloaded} 个。`;
    await loadFavorites();
    await loadVideos();
  } catch (error) {
    statusText.textContent = `同步失败：${error.message}`;
  } finally {
    syncBtn.disabled = false;
    syncBtn.textContent = "立即同步";
  }
});

async function boot() {
  await loadStatus();
  await loadFavorites();
  await loadVideos();
}

boot().catch((error) => {
  statusText.textContent = `启动失败：${error.message}`;
});
