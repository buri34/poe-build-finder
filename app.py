"""PoE Build Finder - Streamlit Web App"""

import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st

DB_PATH = Path(__file__).parent / "builds.db"

st.set_page_config(
    page_title="PoE Build Finder",
    page_icon="⚔️",
    layout="wide",
)

# --- カスタムCSS ---
st.markdown("""
<style>
.build-card {
    border: 1px solid #333;
    border-radius: 10px;
    padding: 16px;
    margin-bottom: 12px;
    background-color: #1a1a2e;
}
.build-name {
    font-size: 1.2em;
    font-weight: bold;
    margin-bottom: 8px;
}
.build-name a {
    color: #e6b800;
    text-decoration: none;
}
.build-name a:hover {
    text-decoration: underline;
}
.tag {
    display: inline-block;
    background-color: #2d2d44;
    color: #ccc;
    padding: 2px 10px;
    border-radius: 12px;
    font-size: 0.8em;
    margin-right: 4px;
    margin-bottom: 4px;
}
.source-badge {
    display: inline-block;
    padding: 2px 10px;
    border-radius: 12px;
    font-size: 0.75em;
    font-weight: bold;
    margin-left: 8px;
}
.source-maxroll { background-color: #1a5276; color: #aed6f1; }
.source-mobalytics { background-color: #6c3483; color: #d7bde2; }
.source-youtube { background-color: #922b21; color: #f5b7b1; }
.pros { color: #58d68d; margin-top: 8px; }
.cons { color: #ec7063; margin-top: 4px; }
.pob-link { margin-top: 8px; }
</style>
""", unsafe_allow_html=True)


@st.cache_data(ttl=300)
def load_builds():
    """builds.db から全ビルドデータを読み込む"""
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query("SELECT * FROM builds", conn)
    conn.close()
    return df


def get_source_badge(source):
    """ソースサイトのバッジHTML"""
    cls = source.lower().replace(" ", "")
    return f'<span class="source-badge source-{cls}">{source}</span>'


def render_tags(tags_str):
    """タグをバッジとして表示するHTML"""
    if not tags_str or pd.isna(tags_str):
        return ""
    tags = [t.strip() for t in tags_str.split(",") if t.strip()]
    return " ".join(f'<span class="tag">{t}</span>' for t in tags)


def render_build_card(row):
    """ビルドカードのHTMLを生成"""
    name = row["name"]
    url = row["url"]
    source = row["source_site"]
    tags_html = render_tags(row.get("tags"))
    pros = row.get("pros", "")
    cons = row.get("cons", "")
    pob_link = row.get("pob_link", "")

    # ビルド名 + ソースバッジ
    html = f'<div class="build-card">'
    html += f'<div class="build-name"><a href="{url}" target="_blank">{name}</a>{get_source_badge(source)}</div>'

    # タグ
    if tags_html:
        html += f'<div style="margin-bottom: 8px;">{tags_html}</div>'

    # Pros
    if pros and not pd.isna(pros):
        pros_formatted = pros.replace("\n", "<br>")
        html += f'<div class="pros"><strong>👍 長所:</strong><br>{pros_formatted}</div>'

    # Cons
    if cons and not pd.isna(cons):
        cons_formatted = cons.replace("\n", "<br>")
        html += f'<div class="cons"><strong>👎 短所:</strong><br>{cons_formatted}</div>'

    # PoBリンク
    if pob_link and not pd.isna(pob_link):
        html += f'<div class="pob-link">🔗 <a href="{pob_link}" target="_blank">Path of Building リンク</a></div>'

    html += "</div>"
    return html


def main():
    st.title("⚔️ PoE Build Finder")
    st.caption("Path of Exile ビルドガイド検索ツール")

    # データ読み込み
    df = load_builds()

    if df.empty:
        st.warning("データベースにビルドがありません。スクレイピングスクリプトを実行してください。")
        return

    # --- サイドバー: 検索フィルタ ---
    st.sidebar.header("🔍 検索フィルタ")

    # キーワード検索
    keyword = st.sidebar.text_input(
        "キーワード検索",
        placeholder="ビルド名やタグで検索...",
    )

    # ソースサイトフィルタ
    all_sources = sorted(df["source_site"].dropna().unique().tolist())
    selected_sources = st.sidebar.multiselect(
        "ソースサイト",
        options=all_sources,
        default=all_sources,
    )

    # タグフィルタ
    all_tags = set()
    for tags_str in df["tags"].dropna():
        for t in tags_str.split(","):
            t = t.strip()
            if t:
                all_tags.add(t)
    all_tags = sorted(all_tags)

    selected_tags = st.sidebar.multiselect(
        "タグ",
        options=all_tags,
    )

    # PoBリンクありのみ
    pob_only = st.sidebar.checkbox("PoBリンクありのみ", value=False)

    # --- フィルタ適用 ---
    filtered = df.copy()

    # ソースフィルタ
    if selected_sources:
        filtered = filtered[filtered["source_site"].isin(selected_sources)]

    # キーワード検索
    if keyword:
        kw = keyword.lower()
        mask = (
            filtered["name"].str.lower().str.contains(kw, na=False)
            | filtered["tags"].str.lower().str.contains(kw, na=False)
        )
        filtered = filtered[mask]

    # タグフィルタ
    if selected_tags:
        def has_tags(tags_str):
            if pd.isna(tags_str):
                return False
            build_tags = {t.strip() for t in tags_str.split(",")}
            return all(t in build_tags for t in selected_tags)

        filtered = filtered[filtered["tags"].apply(has_tags)]

    # PoBフィルタ
    if pob_only:
        filtered = filtered[filtered["pob_link"].notna() & (filtered["pob_link"] != "")]

    # --- メイン画面: 結果表示 ---
    st.markdown(f"**{len(filtered)}** 件のビルドが見つかりました")
    st.divider()

    if filtered.empty:
        st.info("条件に一致するビルドが見つかりませんでした。フィルタを変更してみてください。")
        return

    # カード形式で表示
    for _, row in filtered.iterrows():
        st.markdown(render_build_card(row), unsafe_allow_html=True)


if __name__ == "__main__":
    main()
