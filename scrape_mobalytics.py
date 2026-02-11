"""Mobalytics PoE ビルド一覧をスクレイピングして builds.db に保存する"""

import re
import sqlite3
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

DB_PATH = Path(__file__).parent / "builds.db"
BASE_URL = "https://mobalytics.gg"
GUIDES_URL = f"{BASE_URL}/poe/builds"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

# タグとして認識するキーワード
KNOWN_TAGS = {
    "Starter": "League Starter",
    "End Game": "Endgame",
    "HC": "Hardcore",
    "SSF": "SSF",
    "Verified": "Verified",
    "Speed Leveling": "Speed Leveling",
}


def fetch_builds():
    """一覧ページからビルド情報を取得する（HTML + テキスト両方から抽出）"""
    print(f"📡 {GUIDES_URL} を取得中...")
    resp = requests.get(GUIDES_URL, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    time.sleep(1)

    soup = BeautifulSoup(resp.text, "html.parser")

    # Step 1: HTMLからビルドURLを抽出
    build_urls = {}
    for a in soup.find_all("a", href=re.compile(r"/poe/builds/[a-z]")):
        href = a.get("href", "")
        if href and href != "/poe/builds":
            url = href if href.startswith("http") else BASE_URL + href
            # URLからビルド名を推測
            slug = href.split("/poe/builds/")[-1]
            readable_name = slug.replace("-", " ").title()
            build_urls[url] = {"slug": slug, "fallback_name": readable_name}

    # Step 2: ページ全体のテキストからビルド名とタグを取得
    full_text = soup.get_text(separator="\n", strip=True)

    # ビルド名のパターンを探す（Featured Builds セクション内）
    # 各ビルドのテキストブロックを解析
    build_names_in_text = []
    lines = full_text.split("\n")
    for i, line in enumerate(lines):
        # 長い名前っぽい行（ビルド名の候補）
        if any(keyword in line.lower() for keyword in ["slayer", "elementalist", "jugg",
               "hierophant", "chieftain", "berserker", "necromancer", "pathfinder",
               "deadeye", "saboteur", "gladiator", "champion", "inquisitor",
               "trickster", "assassin", "occultist", "guardian", "ascendant",
               "warden", "raider"]) and len(line) > 15 and len(line) < 150:
            # 前後の行からタグを収集
            context = " ".join(lines[max(0, i-3):min(len(lines), i+5)])
            tags = []
            for key, tag_name in KNOWN_TAGS.items():
                if key in context:
                    tags.append(tag_name)
            build_names_in_text.append({"name": line.strip(), "tags": tags})

    # Step 3: URL とテキスト情報をマッチング
    builds = []
    used_names = set()

    for url, info in build_urls.items():
        slug = info["slug"]
        # テキストからマッチするビルド名を探す
        best_name = info["fallback_name"]
        best_tags = []

        for entry in build_names_in_text:
            name_lower = entry["name"].lower()
            slug_words = slug.replace("-", " ").lower().split()
            # スラッグの主要単語がビルド名に含まれているかチェック
            match_count = sum(1 for w in slug_words if w in name_lower)
            if match_count >= 2 and entry["name"] not in used_names:
                best_name = entry["name"]
                best_tags = entry["tags"]
                used_names.add(entry["name"])
                break

        builds.append({
            "name": best_name,
            "url": url,
            "source_site": "Mobalytics",
            "tags": ", ".join(sorted(set(best_tags))) if best_tags else None,
        })

    return builds


def save_to_db(builds):
    """ビルド情報を builds.db に保存（URL で重複チェック）"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    inserted = 0
    skipped = 0

    for b in builds:
        cursor.execute("SELECT id FROM builds WHERE url = ?", (b["url"],))
        if cursor.fetchone():
            skipped += 1
            continue

        cursor.execute(
            "INSERT INTO builds (name, url, source_site, tags) VALUES (?, ?, ?, ?)",
            (b["name"], b["url"], b["source_site"], b["tags"]),
        )
        inserted += 1

    conn.commit()
    conn.close()
    return inserted, skipped


def main():
    builds = fetch_builds()
    print(f"🔍 {len(builds)} 件のビルドを検出")

    if not builds:
        print("⚠️ ビルドが見つかりませんでした")
        return

    for b in builds:
        print(f"  - {b['name']} [{b['tags'] or 'タグなし'}]")

    inserted, skipped = save_to_db(builds)
    print(f"\n✅ 完了: {inserted} 件追加, {skipped} 件スキップ（重複）")


if __name__ == "__main__":
    main()
