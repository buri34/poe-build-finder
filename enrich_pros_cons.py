"""各ビルドの詳細ページから pros/cons を取得して builds.db を更新する"""

import re
import sqlite3
import subprocess
import json
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

DB_PATH = Path(__file__).parent / "builds.db"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}


def fetch_page_text(url, max_chars=15000):
    """ページのテキストを取得する"""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        return soup.get_text(separator="\n", strip=True)[:max_chars]
    except Exception as e:
        print(f"    ⚠️ 取得失敗: {e}")
        return ""


def extract_pros_cons_mobalytics(text):
    """Mobalytics の Strengths And Weaknesses セクションから抽出"""
    pros = []
    cons = []

    # "Strengths And Weaknesses" セクションを探す
    match = re.search(
        r"Strengths?\s*(?:And|&)\s*Weaknesses?(.*?)(?:Build Variants|Equipment|Passive|Skills|How it Plays|Video|Table of Contents)",
        text, re.DOTALL | re.IGNORECASE
    )

    if match:
        section = match.group(1)
        lines = [l.strip().lstrip("- •▸").strip() for l in section.split("\n") if l.strip()]

        # 通常、前半がpros、後半がcons
        # consの始まりを検出（ネガティブなキーワード）
        neg_keywords = ["need", "require", "lack", "weak", "slow", "expensive", "hard",
                        "difficult", "limited", "low ", "can't", "cannot", "no ", "poor"]

        in_cons = False
        for line in lines:
            if len(line) < 3 or len(line) > 200:
                continue
            line_lower = line.lower()

            # ネガティブキーワードで切り替え判定
            if any(kw in line_lower for kw in neg_keywords) and not in_cons and len(pros) > 0:
                in_cons = True

            if in_cons:
                cons.append(line)
            else:
                pros.append(line)

    return pros, cons


def extract_pros_cons_maxroll(text):
    """Maxroll のページから pros/cons を推測抽出"""
    pros = []
    cons = []

    # Maxrollは明示的なpros/consセクションがないので、
    # ビルド概要テキストからキーワードベースで抽出
    lines = text.split("\n")

    for line in lines:
        line = line.strip()
        if len(line) < 10 or len(line) > 200:
            continue

        line_lower = line.lower()

        # Pros的なキーワード
        pro_patterns = [
            r"great (for|clear|damage|single|boss|map|surviv)",
            r"strong (clear|damage|single|boss|map)",
            r"easy to (play|gear|level|scale)",
            r"doesn't require",
            r"does not require",
            r"budget.?friendly",
            r"cheap",
            r"tanky",
            r"high (damage|dps|clear)",
            r"fast (clear|map|speed)",
            r"good (clear|damage|single|boss|map|surviv|scale)",
            r"excellent",
        ]

        # Cons的なキーワード
        con_patterns = [
            r"struggle",
            r"weak(er|ness)?(\s+to|\s+against|\s+in)?",
            r"(require|need)s?\s+(specific|unique|expensive|investment)",
            r"not (great|good|ideal|suitable)",
            r"lack(s|ing)?",
            r"limited",
            r"squishy",
            r"fragile",
            r"expensive",
            r"difficult",
            r"clunky",
            r"slow(er)?",
        ]

        for pattern in pro_patterns:
            if re.search(pattern, line_lower):
                pros.append(line.lstrip("- •▸").strip())
                break

        for pattern in con_patterns:
            if re.search(pattern, line_lower):
                cons.append(line.lstrip("- •▸").strip())
                break

    return pros[:5], cons[:5]  # 最大5つずつ


def extract_pros_cons_youtube(video_url):
    """YouTube 動画の概要欄から pros/cons を抽出"""
    try:
        result = subprocess.run(
            ["yt-dlp", video_url, "--dump-json", "--no-download"],
            capture_output=True, text=True, timeout=30
        )
        if result.returncode != 0:
            return [], []

        data = json.loads(result.stdout)
        description = data.get("description", "")
    except Exception:
        return [], []

    pros = []
    cons = []

    # 概要欄で Pros/Cons セクションを探す
    lines = description.split("\n")
    current_section = None

    for line in lines:
        stripped = line.strip().lstrip("- •▸✅❌➕➖+").strip()
        line_lower = line.strip().lower()

        if re.match(r"^(pros?|strengths?|advantages?|good)\s*[:：]?\s*$", line_lower):
            current_section = "pros"
            continue
        elif re.match(r"^(cons?|weaknesses?|disadvantages?|bad)\s*[:：]?\s*$", line_lower):
            current_section = "cons"
            continue
        elif line_lower == "" or re.match(r"^(gear|skill|gem|passive|tree|link|timestamp)", line_lower):
            current_section = None
            continue

        if current_section == "pros" and stripped and len(stripped) > 3:
            pros.append(stripped)
        elif current_section == "cons" and stripped and len(stripped) > 3:
            cons.append(stripped)

    # Pros/Consセクションがなくてもキーワードで抽出
    if not pros and not cons:
        for line in lines:
            stripped = line.strip()
            if len(stripped) < 5:
                continue
            lower = stripped.lower()
            if any(w in lower for w in ["tanky", "cheap", "budget", "great clear", "fast", "easy"]):
                pros.append(stripped.lstrip("- •▸").strip())
            elif any(w in lower for w in ["expensive", "squishy", "slow", "clunky", "weak"]):
                cons.append(stripped.lstrip("- •▸").strip())

    return pros[:5], cons[:5]


def main():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # pros/consが空のビルドを取得
    cursor.execute("SELECT id, name, url, source_site FROM builds WHERE (pros IS NULL OR pros = '') AND (cons IS NULL OR cons = '')")
    builds = cursor.fetchall()

    print(f"📝 {len(builds)} 件のビルドの pros/cons を取得します\n")

    updated = 0

    for i, (build_id, name, url, source) in enumerate(builds):
        print(f"[{i+1}/{len(builds)}] {name} ({source})")

        pros = []
        cons = []

        if source == "Maxroll":
            text = fetch_page_text(url)
            pros, cons = extract_pros_cons_maxroll(text)
        elif source == "Mobalytics":
            text = fetch_page_text(url)
            pros, cons = extract_pros_cons_mobalytics(text)
        elif source == "YouTube":
            pros, cons = extract_pros_cons_youtube(url)

        time.sleep(1)  # お行儀よく

        if pros or cons:
            pros_text = "\n".join(f"• {p}" for p in pros) if pros else None
            cons_text = "\n".join(f"• {c}" for c in cons) if cons else None

            cursor.execute(
                "UPDATE builds SET pros = ?, cons = ? WHERE id = ?",
                (pros_text, cons_text, build_id)
            )
            updated += 1
            print(f"  ✅ Pros: {len(pros)}件, Cons: {len(cons)}件")
        else:
            print(f"  ⏭️ pros/cons 見つからず")

    conn.commit()
    conn.close()
    print(f"\n✅ 完了: {updated} / {len(builds)} 件を更新")


if __name__ == "__main__":
    main()
