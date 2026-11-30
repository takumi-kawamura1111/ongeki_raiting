"""sdvx.in の譜面ページへの対応表 sdvx_links.json を作る（標準ライブラリだけで動く）

sdvx.in は他のサイトからデータを読ませない設定のため、アプリからは直接引けない。
このスクリプトで、定数表（reiwa.f5.si）の譜面と sdvx.in の曲を曲名（同名曲はアーティスト）で突き合わせ、
{"定数表の id:難易度": "sdvx.in の id:難易度キー"} を書き出す。譜面ページがある譜面だけ載せる。

使い方: python3 tools/build_sdvx_links.py   （rating_manager/ で実行）
GitHub Actions（.github/workflows/sdvx_links.yml）が毎日実行し、変わっていればコミットする。
"""
import json
import sys
import unicodedata
import urllib.request
from pathlib import Path

CHARTS_URL = "https://reiwa.f5.si/ongeki_record.json"
SDVX_JSON = "https://sdvx.in/ongeki/_/json/{}.json"
SDVX_FILES = [f"songs{i:02d}" for i in range(1, 21)] + ["songs_luna"]
OUT = Path(__file__).resolve().parent.parent / "sdvx_links.json"
# 定数表の難易度 -> sdvx.in の難易度キー（LUNATIC は通常曲なら rem、LUNATIC 専用曲なら luna）
DIFF_KEY = {"BAS": "bsc", "ADV": "adv", "EXP": "exp", "MAS": "mst"}


def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8-sig"))


def norm(s):
    return "".join(unicodedata.normalize("NFKC", s or "").lower().split())


def has_page(level):
    """sdvx.in の levels の値。空・"_"・"_" で始まるもの（譜面ページ未公開）は False"""
    level = str(level or "").strip()
    return bool(level) and not level.startswith("_")


def main():
    charts = fetch_json(CHARTS_URL)
    songs = []  # (sdvx の曲, LUNATIC 専用か)
    for name in SDVX_FILES:
        try:
            data = fetch_json(SDVX_JSON.format(name))
        except ValueError:  # 使われていない番号のファイルは中身が空なので飛ばす
            continue
        songs += [(s, name == "songs_luna") for s in data if s.get("title")]

    by_title = {}
    for song, luna in songs:
        by_title.setdefault(norm(song["title"]), []).append((song, luna))

    links, missing = {}, []
    for c in charts:
        diff = c["diff"]
        if c.get("is_bonus"):
            continue
        cands = []
        for song, luna in by_title.get(norm(c["title"]), []):
            levels = song.get("levels") or {}
            if diff == "LUN":
                key = "luna" if luna else "rem"
            elif luna:
                continue
            else:
                key = DIFF_KEY[diff]
            if has_page(levels.get(key)):
                cands.append((song, key))
        narrowers = (
            lambda x: norm(x[0].get("artist")) == norm(c.get("artist")),  # 同名曲はアーティストで絞る
            # 同じ曲の LUNATIC が2つあるときは、Lv.0 の譜面を LUNATIC 専用曲（luna）の方に当てる
            lambda x: (x[1] == "luna") == (c.get("level") == 0),
        )
        for keep in narrowers:
            if len(cands) > 1:
                cands = [x for x in cands if keep(x)] or cands
        if len(cands) == 1:
            song, key = cands[0]
            links[f"{c['id']}:{diff}"] = f"{song['id']}:{key}"
        else:
            missing.append((c["title"], diff, len(cands)))

    # 取得に失敗して中身が欠けたときに、今の対応表を壊さない（毎日の自動更新で使うため）
    try:
        before = len(json.loads(OUT.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        before = 0
    if len(links) < before * 0.9:
        sys.exit(f"links dropped from {before} to {len(links)}; keeping {OUT.name} as is")

    OUT.write_text(json.dumps(links, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n", encoding="utf-8")
    print(f"{len(links)} charts linked, {len(missing)} not linked -> {OUT.name}")
    for title, diff, n in missing:
        if n > 1:
            print(f"  ambiguous: {title} {diff} ({n})")


if __name__ == "__main__":
    main()
