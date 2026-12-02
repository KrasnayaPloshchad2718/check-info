
import requests
from collections import defaultdict

API_URL = "https://script.google.com/macros/s/AKfycbyOw0kysHldVbRTWNbSwnBsMAx24-oWT6pVDenMM3T_GlYP_yHJb48Q79FzWLPGZiY9/exec"


POINTS = [3, 2, 1]


def get_responses():
    response = requests.get(API_URL, timeout=30)
    response.raise_for_status()
    return response.json()["responses"]


def get_answer(response, title):
    """設問名から回答を取得"""
    for item in response["answers"].values():
        if item["title"] == title:
            return item["answer"]
    return None


def get_latest_responses(responses):
    """同一人物の最新回答だけを残す"""
    latest = {}

    for response in responses:
        class_name = get_answer(response, "クラスを選択")
        number = get_answer(response, "出席番号")

        if class_name is None or number is None:
            continue

        # 同一人物をクラス＋出席番号で識別
        person = (str(class_name), str(number))

        timestamp = response["timestamp"]

        if person not in latest or timestamp > latest[person]["timestamp"]:
            latest[person] = response

    return list(latest.values())


def calculate_scores(responses):
    scores = defaultdict(lambda: defaultdict(int))

    invalid_votes = defaultdict(int)
    valid_votes = defaultdict(int)

    vote_items = ["技術", "一体感", "表現"]

    for response in responses:
        own_class = str(get_answer(response, "クラスを選択"))

        for title in vote_items:
            answers = get_answer(response, title)

            if not isinstance(answers, list):
                continue

            # 自クラスへの投票があれば設問全体を無効
            if own_class in [str(x) for x in answers]:
                invalid_votes[title] += 1
                continue

            valid_votes[title] += 1

            for rank, class_name in enumerate(answers[:3]):
                scores[title][str(class_name)] += POINTS[rank]

    return scores, invalid_votes, valid_votes


def main():
    responses = get_responses()

    print("取得回答数:", len(responses))

    # 最新回答だけを採用
    responses = get_latest_responses(responses)

    print("有効な回答者数:", len(responses))

    scores, invalid, valid = calculate_scores(responses)

    print("\n========== 無効票・有効票 ==========")

    for title in ["技術", "一体感", "表現"]:
        print(
            f"{title}: 有効 {valid[title]}件 / "
            f"無効 {invalid[title]}件"
        )

    print("\n========== 項目別集計 ==========")

    total = defaultdict(int)

    for title in ["技術", "一体感", "表現"]:
        print(f"\n【{title}】")

        ranking = sorted(
            scores[title].items(),
            key=lambda x: x[1],
            reverse=True
        )

        for class_name, point in ranking:
            print(f"{class_name}: {point} pt")
            total[class_name] += point

    print("\n========== 総合ランキング ==========")

    ranking = sorted(
        total.items(),
        key=lambda x: x[1],
        reverse=True
    )

    for rank, (class_name, point) in enumerate(ranking, 1):
        print(f"{rank}位: {class_name} - {point} pt")


if __name__ == "__main__":
    main()
