
import time
import threading
import requests

from datetime import datetime, timezone
from collections import defaultdict
from flask import Flask, jsonify, render_template


# ==========================================
# 設定
# ==========================================

app = Flask(__name__)

# Google Apps Script Web App URL
GAS_URL = "https://script.google.com/macros/s/AKfycbyOw0kysHldVbRTWNbSwnBsMAx24-oWT6pVDenMM3T_GlYP_yHJb48Q79FzWLPGZiY9/exec"

# データ取得間隔（秒）
UPDATE_INTERVAL = 5

# 設問名と順位ごとの配点
CATEGORY_POINTS = {
    "表現が豊かだったクラス": [3, 2, 1],
    "一体感のあったクラス": [3, 2, 1],
    "素晴らしかったと思うクラス": [5, 4, 3],
}


# ==========================================
# キャッシュ
# ==========================================

cache = {
    "response_count": 0,
    "unique_voters": 0,
    "categories": {},
    "total": [],
    "updated_at": None,
    "error": None,
}

cache_lock = threading.Lock()
polling_lock = threading.Lock()
polling_thread = None


# ==========================================
# 基本処理
# ==========================================

def get_answer(response, title):
    """
    指定した設問名の回答を取得する。
    """

    answers = response.get("answers", {})

    if not isinstance(answers, dict):
        return None

    for answer_data in answers.values():
        if not isinstance(answer_data, dict):
            continue

        if answer_data.get("title") == title:
            return answer_data.get("answer")

    return None


def normalize_text(value):
    """
    クラス名や出席番号を文字列として統一する。
    """

    if value is None:
        return ""

    return str(value).strip()


def parse_timestamp(value):
    """
    ISO形式の日時をdatetimeに変換する。
    """

    if not value:
        return datetime.min.replace(tzinfo=timezone.utc)

    try:
        value = str(value).replace("Z", "+00:00")
        result = datetime.fromisoformat(value)

        if result.tzinfo is None:
            result = result.replace(tzinfo=timezone.utc)

        return result

    except (ValueError, TypeError):
        return datetime.min.replace(tzinfo=timezone.utc)


def class_sort_key(class_name):
    """
    クラス名を数字順に並べるためのキー。
    全角数字にも対応する。
    """

    import unicodedata

    normalized = unicodedata.normalize("NFKC", str(class_name))

    digits = ""

    for char in normalized:
        if char.isdigit():
            digits += char
        else:
            break

    if digits:
        return (0, int(digits), normalized)

    return (1, 999, normalized)


# ==========================================
# Google Formsデータ取得
# ==========================================

def fetch_responses():
    """
    GASから回答データを取得する。
    """

    response = requests.get(
        GAS_URL,
        timeout=30
    )

    response.raise_for_status()

    data = response.json()

    if not isinstance(data, dict):
        raise ValueError("GASの返却データが不正です")

    responses = data.get("responses", [])

    if not isinstance(responses, list):
        raise ValueError("responsesがリストではありません")

    return responses


# ==========================================
# 最新回答の抽出
# ==========================================

def get_latest_responses(responses):
    """
    クラスと出席番号が同じ回答は、
    timestampが最も新しいものだけ残す。
    """

    latest = {}

    for response in responses:

        own_class = normalize_text(
            get_answer(response, "クラスを選択")
        )

        attendance_number = normalize_text(
            get_answer(response, "出席番号")
        )

        # 回答者情報がない回答は除外
        if not own_class or not attendance_number:
            continue

        key = (own_class, attendance_number)

        timestamp = parse_timestamp(
            response.get("timestamp")
        )

        if key not in latest:
            latest[key] = response
            continue

        old_timestamp = parse_timestamp(
            latest[key].get("timestamp")
        )

        if timestamp >= old_timestamp:
            latest[key] = response

    return list(latest.values())


# ==========================================
# ランキング作成
# ==========================================

def make_ranking(scores):
    """
    得点からランキングを作成する。
    同点の場合は同じ順位にする。
    """

    items = sorted(
        scores.items(),
        key=lambda item: (
            -item[1],
            class_sort_key(item[0])
        )
    )

    ranking = []

    previous_points = None
    current_rank = 0

    for index, (class_name, points) in enumerate(items):

        if points != previous_points:
            current_rank = index + 1

        ranking.append({
            "rank": current_rank,
            "class": class_name,
            "points": points,
        })

        previous_points = points

    return ranking


# ==========================================
# 集計処理
# ==========================================

def process_responses(responses):

    # 最新回答のみ抽出
    latest_responses = get_latest_responses(responses)

    # 回答者数
    unique_voters = len(latest_responses)

    # 項目別得点
    category_scores = {
        category: defaultdict(int)
        for category in CATEGORY_POINTS
    }

    # 項目別の有効・無効投票数
    valid_votes = {
        category: 0
        for category in CATEGORY_POINTS
    }

    invalid_votes = {
        category: 0
        for category in CATEGORY_POINTS
    }

    # 総合得点
    total_scores = defaultdict(int)

    # --------------------------------------
    # 回答ごとの集計
    # --------------------------------------

    for response in latest_responses:

        own_class = normalize_text(
            get_answer(response, "クラスを選択")
        )

        if not own_class:
            continue

        # 各設問を処理
        for category, points in CATEGORY_POINTS.items():

            answer = get_answer(response, category)

            # リスト形式以外は無効
            if not isinstance(answer, list):
                continue

            # 空回答は無視
            if not answer:
                continue

            # 回答を文字列に統一
            answer = [
                normalize_text(item)
                for item in answer
                if normalize_text(item)
            ]

            if not answer:
                continue

            # ----------------------------------
            # 自分のクラスへの投票を確認
            # ----------------------------------

            if own_class in answer:

                # この項目だけ無効
                invalid_votes[category] += 1
                continue

            # ----------------------------------
            # 順位に応じて加点
            # ----------------------------------

            valid_votes[category] += 1

            for index, voted_class in enumerate(answer[:3]):

                if index >= len(points):
                    break

                point = points[index]

                category_scores[category][voted_class] += point
                total_scores[voted_class] += point

    # ======================================
    # 項目別ランキング
    # ======================================

    categories_result = {}

    for category in CATEGORY_POINTS:

        ranking = make_ranking(
            category_scores[category]
        )

        categories_result[category] = {
            "valid_votes": valid_votes[category],
            "invalid_votes": invalid_votes[category],
            "ranking": ranking,
        }

    # ======================================
    # 総合ランキング
    # ======================================

    total_ranking = make_ranking(total_scores)

    # ======================================
    # 結果
    # ======================================

    result = {
        "response_count": len(responses),
        "unique_voters": unique_voters,
        "categories": categories_result,
        "total": total_ranking,
        "updated_at": datetime.now().astimezone().isoformat(),
        "error": None,
    }

    return result


# ==========================================
# 定期更新
# ==========================================

def update_data():

    print("[SYSTEM] Polling thread started")

    while True:

        try:
            # GASから取得
            responses = fetch_responses()

            # 集計
            result = process_responses(responses)

            # キャッシュ更新
            with cache_lock:
                cache.clear()
                cache.update(result)

            print(
                f"[UPDATE] {len(responses)} responses / "
                f"{result['unique_voters']} unique voters"
            )

        except Exception as e:

            error_message = str(e)

            print(f"[ERROR] {error_message}")

            with cache_lock:
                cache["error"] = error_message

        time.sleep(UPDATE_INTERVAL)


def start_polling():

    global polling_thread

    with polling_lock:

        if polling_thread is not None and polling_thread.is_alive():
            return

        polling_thread = threading.Thread(
            target=update_data,
            daemon=True
        )

        polling_thread.start()


# ==========================================
# Flask
# ==========================================

@app.before_request
def ensure_polling():
    """
    最初のアクセス時にポーリングを開始する。
    Gunicornでも動作させるための処理。
    """

    start_polling()


@app.route("/")
def index():

    return render_template("index.html")


@app.route("/api/results")
def api_results():

    with cache_lock:
        result = dict(cache)

    return jsonify(result)


@app.route("/health")
def health():

    with cache_lock:
        return jsonify({
            "status": "ok",
            "updated_at": cache["updated_at"],
            "error": cache["error"],
        })


# ==========================================
# ローカル実行
# ==========================================

if __name__ == "__main__":

    start_polling()

    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False
    )
