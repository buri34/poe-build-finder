"""Maxroll PoE ビルドガイド一覧をスクレイピングして builds.db に保存する"""

import re
import sqlite3
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

DB_PATH = Path(__file__).parent / "builds.db"
BASE_URL = "https://maxroll.gg"
GUIDES_URL = f"{BASE_URL}/poe/build-guides"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

# タグとして認識するキーワード
KNOWN_TAGS = {"League Starter", "Bossing", "Mapping", "Endgame"}


def fetch_builds():
    """一覧ページからビルド情報を取得する"""
    print(f"📡 {GUIDES_URL} を取得中...")
    resp = requests.get(GUIDES_URL, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    time.sleep(1)

    soup = BeautifulSoup(resp.text, "html.parser")

    builds = []

    # リンク要素からビルド情報を抽出
    for link in soup.find_all("a", href=re.compile(r"/poe/build-guides/.+")):
        href = link.get("href", "")

        # サブページリンクは除外（タブやフィルタなど）
        if not href or href == "/poe/build-guides" or "#" in href:
            continue

        url = href if href.startswith("http") else BASE_URL + href
        text = link.get_text(separator="|", strip=True)

        if not text:
            continue

        # テキストからビルド名とタグを抽出
        # 典型的なパターン: "ビルド名 League Starter クラス|アセンダンシー By | Last Updated: ..."
        # タグを抽出
        tags_found = [t for t in KNOWN_TAGS if t in text]

        # ビルド名を抽出（最初の部分、タグやメタ情報の前）
        name_part = text.split("By")[0] if "By" in text else text.split("|")[0]
        # クラス名を除去
        for cls in ["Ranger", "Witch", "Shadow", "Duelist", "Templar", "Marauder", "Scion",
                     "Deadeye", "Pathfinder", "Raider", "Necromancer", "Elementalist", "Occultist",
                     "Saboteur", "Assassin", "Trickster", "Slayer", "Gladiator", "Champion",
                     "Inquisitor", "Hierophant", "Guardian", "Juggernaut", "Berserker", "Chieftain",
                     "Ascendant"]:
            name_part = name_part.replace(cls, "")
        # タグ文字列も除去
        for t in KNOWN_TAGS:
            name_part = name_part.replace(t, "")
        name_part = re.sub(r"\|+", " ", name_part).strip()
        name_part = re.sub(r"\s+", " ", name_part).strip()

        if not name_part or len(name_part) < 3:
            continue

        builds.append({
            "name": name_part,
            "url": url,
            "source_site": "Maxroll",
            "tags": ", ".join(sorted(tags_found)) if tags_found else None,
        })

    # URL で重複排除
    seen = set()
    unique_builds = []
    for b in builds:
        if b["url"] not in seen:
            seen.add(b["url"])
            unique_builds.append(b)

    return unique_builds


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
