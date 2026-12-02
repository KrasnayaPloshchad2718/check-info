
const API_URL = "/api/results";
const UPDATE_INTERVAL = 5000;

// 全体表示の状態を保持
const expandedRankings = new Set();

let isFetching = false;

function escapeHTML(value) {
    return String(value).replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;"
    })[char]);
}

// ==============================
// Ranking HTML
// ==============================

function createRankingHTML(ranking, id) {

    if (!Array.isArray(ranking) || ranking.length === 0) {
        return '<p class="loading">データがありません。</p>';
    }

    const expanded = expandedRankings.has(id);

    const visibleRanking = expanded
        ? ranking
        : ranking.slice(0, 5);

    const rankingHTML = visibleRanking.map(item => `
        <div class="ranking-item">
            <span class="rank">${escapeHTML(item.rank)}位</span>
            <span class="class-name">${escapeHTML(item.class)}</span>
            <span class="points">${escapeHTML(item.points)} pt</span>
        </div>
    `).join("");

    if (ranking.length <= 5) {
        return rankingHTML;
    }

    return `
        ${rankingHTML}

        <button
            class="ranking-toggle"
            type="button"
            data-ranking-id="${escapeHTML(id)}"
        >
            ${expanded ? "閉じる" : "全体を表示"}
            <span>${expanded ? "▲" : "▼"}</span>
        </button>
    `;
}

// ==============================
// Category rendering
// ==============================

function renderCategories(categories) {

    const container = document.getElementById("categories");

    if (!container) return;

    container.innerHTML = Object.entries(categories)
        .map(([title, data]) => `
            <section class="category-card">

                <h2>${escapeHTML(title)}</h2>

                <div class="vote-info">
                    <span>
                        有効 ${escapeHTML(data.valid_votes ?? 0)}票
                    </span>

                    <span>
                        無効 ${escapeHTML(data.invalid_votes ?? 0)}票
                    </span>
                </div>

                <div class="ranking">
                    ${createRankingHTML(
                        data.ranking,
                        "category-" + title
                    )}
                </div>

            </section>
        `).join("");
}

// ==============================
// Total ranking
// ==============================

function renderTotal(ranking) {

    const container = document.getElementById("total-ranking");

    if (!container) return;

    container.innerHTML = createRankingHTML(
        ranking,
        "total"
    );
}

// ==============================
// Toggle button
// ==============================

document.addEventListener("click", event => {

    const button = event.target.closest(".ranking-toggle");

    if (!button) return;

    const id = button.dataset.rankingId;

    if (expandedRankings.has(id)) {
        expandedRankings.delete(id);
    } else {
        expandedRankings.add(id);
    }

    fetchResults();
});

// ==============================
// Status
// ==============================

function updateStatus(data) {

    const status = document.getElementById("status");
    const updated = document.getElementById("updated");

    if (status) {

        if (data.error) {
            status.textContent = "更新エラー";
            status.className = "status error";
        } else {
            status.textContent = "接続中";
            status.className = "status connected";
        }
    }

    if (updated) {

        if (data.updated_at) {

            const date = new Date(data.updated_at);

            updated.textContent =
                "最終更新: " + date.toLocaleString("ja-JP");

        } else {

            updated.textContent = "データ取得待機中";
        }
    }

    const responseCount = document.getElementById("response-count");
    const voterCount = document.getElementById("voter-count");

    if (responseCount) {
        responseCount.textContent = data.response_count ?? 0;
    }

    if (voterCount) {
        voterCount.textContent = data.unique_voters ?? 0;
    }
}

// ==============================
// Render
// ==============================

function renderResults(data) {

    renderCategories(data.categories || {});
    renderTotal(data.total || []);
}

// ==============================
// Fetch API
// ==============================

async function fetchResults() {

    if (isFetching) return;

    isFetching = true;

    try {

        const response = await fetch(API_URL, {
            method: "GET",
            cache: "no-store"
        });

        if (!response.ok) {
            throw new Error(`HTTP ${response.status}`);
        }

        const data = await response.json();

        renderResults(data);
        updateStatus(data);

    } catch (error) {

        console.error("データ取得エラー:", error);

        const status = document.getElementById("status");

        if (status) {
            status.textContent = "通信エラー";
            status.className = "status error";
        }

    } finally {

        isFetching = false;
    }
}

// ==============================
// Initialize
// ==============================

document.addEventListener("DOMContentLoaded", () => {

    fetchResults();

    setInterval(fetchResults, UPDATE_INTERVAL);

});
