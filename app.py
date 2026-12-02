
import time
import threading
import requests

from datetime import datetime, timezone
from collections import defaultdict
from flask import Flask, jsonify, render_template

app = Flask(__name__)

# ==============================
# Settings
# ==============================

GAS_URL = "https://script.google.com/macros/s/AKfycbyOw0kysHldVbRTWNbSwnBsMAx24-oWT6pVDenMM3T_GlYP_yHJb48Q79FzWLPGZiY9/exec"

POLL_INTERVAL = 5
REQUEST_TIMEOUT = 30

VOTE_ITEMS = ["技術", "一体感", "表現"]
POINTS = [3, 2, 1]

# ==============================
# Cache
# ==============================

cache_lock = threading.Lock()

cache = {
    "response_count": 0,
    "unique_voters": 0,
    "categories": {},
    "total": [],
    "updated_at": None,
    "error": None
}

# ==============================
# Google Forms API
# ==============================

def fetch_responses():

    if not GAS_URL:
        raise ValueError("GAS_URL が設定されていません")

    response = requests.get(
        GAS_URL,
        timeout=REQUEST_TIMEOUT
    )

    response.raise_for_status()

    data = response.json()

    if "responses" not in data:
        raise ValueError("GASのレスポンスにresponsesがありません")

    return data["responses"]


# ==============================
# Answer extraction
# ==============================

def get_answer(response, title):

    for item in response.get("answers", {}).values():

        if item.get("title") == title:
            return item.get("answer")

    return None


# ==============================
# Latest response selection
# ==============================

def get_latest_responses(responses):

    latest = {}

    for response in responses:

        own_class = get_answer(
            response,
            "クラスを選択"
        )

        number = get_answer(
            response,
            "出席番号"
        )

        if own_class is None or number is None:
            continue

        person = (
            str(own_class).strip(),
            str(number).strip()
        )

        timestamp = response.get("timestamp", "")

        if (
            person not in latest
            or timestamp >= latest[person].get("timestamp", "")
        ):
            latest[person] = response

    return list(latest.values())


# ==============================
# Score calculation
# ==============================

def calculate_scores(responses):

    scores = defaultdict(lambda: defaultdict(int))

    invalid_votes = defaultdict(int)
    valid_votes = defaultdict(int)

    classes = set()

    for response in responses:

        own_class = str(
            get_answer(response, "クラスを選択")
        ).strip()

        classes.add(own_class)

        for title in VOTE_ITEMS:

            answers = get_answer(response, title)

            if not isinstance(answers, list):
                continue

            answers = [
                str(x).strip()
                for x in answers
            ]

            # 自分のクラスへの投票があれば
            # その項目の投票全体を無効化

            if own_class in answers:

                invalid_votes[title] += 1
                continue

            valid_votes[title] += 1

            for rank, class_name in enumerate(answers[:3]):

                classes.add(class_name)

                scores[title][class_name] += POINTS[rank]

    return (
        scores,
        valid_votes,
        invalid_votes,
        classes
    )


# ==============================
# Ranking
# ==============================

def class_sort_key(class_name):

    try:
        return int(
            class_name.replace("組", "")
        )

    except ValueError:
        return 999


def make_ranking(score_dict, classes):

    result = []

    for class_name in classes:

        result.append({
            "class": class_name,
            "points": score_dict.get(class_name, 0)
        })

    result.sort(
        key=lambda x: (
            -x["points"],
            class_sort_key(x["class"])
        )
    )

    for index, item in enumerate(result):

        if index > 0 and (
            item["points"] == result[index - 1]["points"]
        ):

            item["rank"] = result[index - 1]["rank"]

        else:

            item["rank"] = index + 1

    return result


# ==============================
# Full processing
# ==============================

def process_responses(responses):

    latest = get_latest_responses(responses)

    scores, valid, invalid, classes = calculate_scores(
        latest
    )

    categories = {}

    for title in VOTE_ITEMS:

        categories[title] = {

            "valid_votes": valid[title],

            "invalid_votes": invalid[title],

            "ranking": make_ranking(
                scores[title],
                classes
            )
        }

    # 総合得点

    total_scores = defaultdict(int)

    for title in VOTE_ITEMS:

        for class_name, point in scores[title].items():

            total_scores[class_name] += point

    total = make_ranking(
        total_scores,
        classes
    )

    return {

        "response_count": len(responses),

        "unique_voters": len(latest),

        "categories": categories,

        "total": total,

        "updated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "error": None
    }


# ==============================
# Background polling
# ==============================

def update_data():

    while True:

        try:

            responses = fetch_responses()

            result = process_responses(responses)

            with cache_lock:

                cache.clear()
                cache.update(result)

            print(
                f"[UPDATE] {len(responses)} responses / "
                f"{len(result['total'])} classes / "
                f"updated_at={result['updated_at']}",
                flush=True
            )

        except Exception as e:

            print(
                "[ERROR]",
                repr(e),
                flush=True
            )

            with cache_lock:

                cache["error"] = str(e)

        time.sleep(POLL_INTERVAL)


# ==============================
# Background thread control
# ==============================

polling_thread = None
polling_lock = threading.Lock()


def start_polling():

    global polling_thread

    with polling_lock:

        if (
            polling_thread is None
            or not polling_thread.is_alive()
        ):

            polling_thread = threading.Thread(
                target=update_data,
                daemon=True
            )

            polling_thread.start()

            print(
                "[SYSTEM] Polling thread started",
                flush=True
            )


# ==============================
# Start polling on request
# ==============================

@app.before_request
def ensure_polling():

    start_polling()


# ==============================
# HTML
# ==============================

@app.route("/")
def index():

    return render_template("index.html")


# ==============================
# API endpoints
# ==============================

@app.route("/api/results")
def results():

    with cache_lock:

        return jsonify(cache)


@app.route("/health")
def health():

    with cache_lock:

        return jsonify({

            "status": "ok",

            "updated_at": cache["updated_at"],

            "error": cache["error"]

        })


# ==============================
# Main
# ==============================

if __name__ == "__main__":

    start_polling()

    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False
    )
