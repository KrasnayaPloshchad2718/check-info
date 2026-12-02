
const API_URL = "/api/results";
const UPDATE_INTERVAL = 5000;

let isFetching = false;

// ==============================
// HTML escape
// ==============================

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
// Status
// ==============================

function updateStatus(data) {

    const status = document.getElementById("status");
    const updated = document.getElementById("updated");

    if (status) {

        if (data.error) {
            status.textContent = "更新エラー（前回のデータを表示中）";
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

    const responseCount =
        document.getElementById("response-count");

    const voterCount =
        document.getElementById("voter-count");

    if (responseCount) {
        responseCount.textContent =
            data.response_count ?? 0;
    }

    if (voterCount) {
        voterCount.textContent =
            data.unique_voters ?? 0;
    }
}

// ==============================
// Ranking HTML
// ==============================

function createRankingHTML(ranking) {

    if (!Array.isArray(ranking) || ranking.length === 0) {
        return '<p class="loading">データがありません。</p>';
    }

    return ranking.map(item => `
        <div class="ranking-item">

            <span class="rank">
                ${escapeHTML(item.rank)}位
            </span>

            <span class="class-name">
                ${escapeHTML(item.class)}
            </span>

            <span class="points">
                ${escapeHTML(item.points)} pt
            </span>

        </div>
    `).join("");
}

// ==============================
// Category ranking
// ==============================

function renderCategories(categories) {

    const container =
        document.getElementById("categories");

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
                    ${createRankingHTML(data.ranking)}
                </div>

            </section>

        `).join("");
}

// ==============================
// Total ranking
// ==============================

function renderTotal(ranking) {

    const container =
        document.getElementById("total-ranking");

    if (!container) return;

    container.innerHTML =
        createRankingHTML(ranking);
}

// ==============================
// Render all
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

        const status =
            document.getElementById("status");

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

    // 初回取得
    fetchResults();

    // 5秒ごとに更新
    setInterval(fetchResults, UPDATE_INTERVAL);

});
