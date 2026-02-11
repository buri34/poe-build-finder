"""builds.db を初期化するスクリプト"""

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "builds.db"


def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS builds (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            url TEXT,
            source_site TEXT,
            tags TEXT,
            pros TEXT,
            cons TEXT,
            pob_link TEXT
        )
    """)

    conn.commit()
    conn.close()
    print(f"✅ データベースを初期化しました: {DB_PATH}")


if __name__ == "__main__":
    init_db()
