"""YouTube から PoE ビルドガイド動画を検索し、PoBリンク付きのものを builds.db に保存する"""

import json
import re
import sqlite3
import subprocess
import time
from pathlib import Path

DB_PATH = Path(__file__).parent / "builds.db"

SEARCH_QUERY = "Path of Exile 3.27 build guide"
MAX_RESULTS = 40

# タグ抽出用キーワード
TAG_KEYWORDS = {
    "league starter": "League Starter",
    "starter": "League Starter",
    "budget": "Budget",
    "cheap": "Cheap",
    "tanky": "Tanky",
    "tank": "Tanky",
    "bossing": "Bossing",
    "boss killer": "Bossing",
    "mapping": "Mapping",
    "map": "Mapping",
    "endgame": "Endgame",
    "end game": "Endgame",
    "speed": "Speed",
    "fast": "Speed",
    "ssf": "SSF",
    "hardcore": "Hardcore",
}

# PoBリンクのパターン
POB_PATTERNS = [
    r"https?://pobb\.in/[^\s\)\]\"'<>]+",
    r"https?://pastebin\.com/[^\s\)\]\"'<>]+",
]


def search_videos():
    """yt-dlp で YouTube 検索し、動画情報を取得する"""
    print(f"🔍 YouTube で「{SEARCH_QUERY}」を検索中...")

    cmd = [
        "yt-dlp",
        f"ytsearch{MAX_RESULTS}:{SEARCH_QUERY}",
        "--dump-json",
        "--no-download",
        "--flat-playlist",
    ]

    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)

    if result.returncode != 0:
        print(f"⚠️ 検索エラー: {result.stderr[:200]}")
        return []

    videos = []
    for line in result.stdout.strip().split("\n"):
        if line.strip():
            try:
                videos.append(json.loads(line))
            except json.JSONDecodeError:
                continue

    print(f"📺 {len(videos)} 件の動画を取得")
    return videos


def get_video_description(video_url):
    """個別動画の概要欄を取得する"""
    cmd = [
        "yt-dlp",
        video_url,
        "--dump-json",
        "--no-download",
    ]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode == 0:
            data = json.loads(result.stdout)
            return data.get("description", "")
    except (subprocess.TimeoutExpired, json.JSONDecodeError):
        pass

    return ""


def extract_pob_links(text):
    """テキストから PoB リンクを抽出する"""
    links = []
    for pattern in POB_PATTERNS:
        links.extend(re.findall(pattern, text))
    return links


def extract_tags(title, description=""):
    """タイトルと概要欄からタグを抽出する"""
    combined = (title + " " + description).lower()
    tags = set()

    for keyword, tag_name in TAG_KEYWORDS.items():
        if keyword in combined:
            tags.add(tag_name)

    return sorted(tags)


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
            "INSERT INTO builds (name, url, source_site, tags, pob_link) VALUES (?, ?, ?, ?, ?)",
            (b["name"], b["url"], b["source_site"], b["tags"], b["pob_link"]),
        )
        inserted += 1

    conn.commit()
    conn.close()
    return inserted, skipped


def main():
    # Step 1: 検索で動画一覧を取得
    videos = search_videos()
    if not videos:
        print("⚠️ 動画が見つかりませんでした")
        return

    builds = []

    # Step 2: 各動画の概要欄を取得し、PoBリンクをチェック
    for i, video in enumerate(videos):
        video_id = video.get("id", "")
        title = video.get("title", "")
        url = video.get("url") or f"https://www.youtube.com/watch?v={video_id}"

        print(f"  [{i+1}/{len(videos)}] {title[:60]}...")

        # 概要欄を取得
        description = get_video_description(url)
        time.sleep(1)  # お行儀よく

        # PoBリンクを探す
        pob_links = extract_pob_links(description)

        if not pob_links:
            print(f"    → PoBリンクなし、スキップ")
            continue

        # タグを抽出
        tags = extract_tags(title, description)

        builds.append({
            "name": title,
            "url": url,
            "source_site": "YouTube",
            "tags": ", ".join(tags) if tags else None,
            "pob_link": pob_links[0],  # 最初のPoBリンクを保存
        })

        print(f"    ✅ PoB: {pob_links[0][:50]}... タグ: {tags}")

    print(f"\n🎯 PoBリンク付きビルド: {len(builds)} 件 / {len(videos)} 件中")

    if builds:
        inserted, skipped = save_to_db(builds)
        print(f"✅ 完了: {inserted} 件追加, {skipped} 件スキップ（重複）")
    else:
        print("⚠️ PoBリンク付きの動画が見つかりませんでした")


if __name__ == "__main__":
    main()
