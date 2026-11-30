"""上部のレート表示、枠タブ（候補曲を含む）と、画像保存（ヘッダー右上の撮影ボタン。グラフタブではグラフを保存）"""
import html
import math

from pyodide.ffi import create_once_callable, to_js
from pyscript import when, window

import snapshot
from candidates import all_candidates
from dom import el, fmt, js_obj, share_or_download, today_str, toast
from page_graph import graph_snapshot
from parts import (DIFF_STYLE, FRAME_META, SCORE_BAR_EM, fit_score_bars, jacket_bottom, jacket_url, lamp_badge,
                   lamp_fs, lamp_medals, score_bar, score_text)
from rating import BEST_FRAME_SIZE, NEW_FRAME_SIZE, PLAT_FRAME_SIZE, get_rank, rating_tier
from store import charts, frames, new_versions, recompute, records, state
from tabs import on_show, show_tab

DISPLAY_GAP = 4
DISPLAY_COLS = 5
DISPLAY_SLOTS = max(BEST_FRAME_SIZE, PLAT_FRAME_SIZE)
TITLE_FS = 1.15  # 曲名の文字サイズ（fに対する倍率）
TITLE_H = TITLE_FS * 1.3 + 0.3


def recalc():
    """記録が変わったときに呼ぶ。レートを計算し直し、上部と枠タブを描き直す"""
    recompute()
    render_header()
    render_frames()


# ---------- 上部のレート ----------

def floor4(x: float) -> float:
    return math.floor(round(x, 9) * 10000) / 10000


def stats_items():
    """(枠, 表示名, 値)。ベ枠・新曲枠は平均、P枠はレートへの寄与（合計÷50）"""
    return (("best", "ベ枠", frames["sums"]["best"] / BEST_FRAME_SIZE),
            ("new", "新曲枠", frames["sums"]["new"] / NEW_FRAME_SIZE),
            ("plat", "P枠", frames["sums"]["plat"] / PLAT_FRAME_SIZE))


def stats_boxes(current=None):
    """
    ヘッダーの各枠の箱。値は小数第4位まで（切り捨て）：
    ベ枠・新曲枠は平均、P枠はレートへの寄与（合計÷50）
    current を渡すと、その枠の箱を枠線で強調する
    """
    parts = []
    for name, label, value in stats_items():
        size = FRAME_META[name][1]
        ring = "ring-1 ring-slate-400" if name == current else ""
        # 値は白で、見出しより一回り大きく太くして目立たせる
        parts.append(f"""
        <div class="bg-slate-900/60 rounded-lg px-1.5 py-1 min-w-[58px] {ring}" data-frame="{name}">
          <div class="text-slate-400 whitespace-nowrap">{label} {len(frames[name])}/{size}</div>
          <div class="font-mono font-extrabold text-white text-[12px] leading-snug">{floor4(value):.4f}</div>
        </div>""")
    # 候補曲（枠に入っていないが入りそうな譜面）の箱。値はないので小さく
    ring = "ring-1 ring-slate-400" if current == "cand" else ""
    parts.append(f"""
        <div class="bg-slate-900/60 rounded-lg px-1 py-1 flex flex-col items-center justify-center {ring}" data-frame="cand">
          <i class="fa-solid fa-arrow-trend-up text-cyan-300 text-[11px]"></i>
          <div class="text-slate-400 whitespace-nowrap mt-0.5">候補</div>
        </div>""")
    return "".join(parts)


def render_header():
    el("total-rating").textContent = fmt(frames["total"])
    el("total-rating").setAttribute("data-tier", rating_tier(frames["total"]))
    # 表示中の枠を強調し、箱のタップで枠を切り替える
    el("total-breakdown").innerHTML = stats_boxes(current=state["frame"])


@when("click", "#total-breakdown")
def on_header_frame(event):
    box = event.target.closest("[data-frame]")
    if box is None:
        return
    state["frame"] = box.getAttribute("data-frame")
    render_header()
    # 他のタブから押したときは枠タブに移る（show_tab が枠を描き直す）
    if state["tab"] == "frames":
        render_frames()
    else:
        show_tab("frames")


# ---------- 枠のカード ----------

def display_layout(width, height, gap=DISPLAY_GAP):
    """
    枠のカードのレイアウト。どの枠も5列で、カードの大きさは50曲が収まるサイズに揃える
    （新曲枠など曲が少ない枠も同じ見た目にするため）。高さが足りない分はジャケットを縮める。
    戻り値: (列数, 行の高さ, 文字サイズ, ジャケット1辺)
    """
    cols = DISPLAY_COLS
    rows = -(-DISPLAY_SLOTS // cols)
    w = (width - gap * (cols - 1)) / cols
    row_h = (height - gap * (rows - 1)) / rows
    f = min(w * 0.08, row_h * 0.12, 13)
    info_min = f * 3.7  # "17.337" が収まる最小幅
    jacket = max(0, int(min(w - info_min - 2, row_h - f * TITLE_H)))
    # 縦に余裕がある場合は行を詰め、余白は上下に回す（呼び出し側で中央寄せ）
    row_h = min(row_h, (jacket + f * TITLE_H) * 1.15)
    return cols, row_h, f, jacket


# 最後に更新した日に枠を更新した曲の NEW 札。大きさは難易度の札（f*0.75）の1.6倍
NEW_STYLE = "bg-gradient-to-r from-pink-500 to-orange-400 text-white"
NEW_FS = 0.75 * 1.6


def display_card(c, no, value, rec, f, jacket, plat, new=False, value_label=None):
    ring, badge = DIFF_STYLE[c["diff"]]
    small = f"{f * 0.7:.1f}px"
    score = rec.get("score", 0)
    bar_fs = min(jacket / SCORE_BAR_EM, f * 1.2)
    if plat:
        # P枠はジャケット上に難易度と★だけを出す（ランプ・クリアランクは出さない）
        star = rec.get("star", 0)
        main = (f'<span class="text-yellow-300">{"★" * min(star, 5)}</span>'
                + ('<span class="text-white">虹</span>' if star == 6 else ""))
        rank, lamp = "", ""
    else:
        main = score_text(score)
        rank = get_rank(score) if score else ""
        lamp = lamp_badge(rec, lamp_fs(bar_fs))
    return f"""
    <div data-key="{c['key']}" class="jacket-card flex flex-col justify-center min-w-0 cursor-pointer">
      <div class="flex gap-0.5">
        <div class="flex-1 min-w-0 flex flex-col justify-between leading-tight py-px" style="height:{jacket}px">
          <span class="font-black font-mono text-slate-200" style="font-size:{round(f * 1.05)}px">#{no}</span>
          <span>
            <span class="block text-slate-400" style="font-size:{small}">CONST</span>
            <span class="block font-mono font-bold rounded-sm px-[0.2em] w-fit {badge}" style="font-size:{round(f)}px">{c["const"]:.1f}</span>
          </span>
          <span>
            <span class="block text-slate-400" style="font-size:{small}">{value_label or ("P-RATE" if plat else "RATING")}</span>
            <span class="block font-mono font-bold text-white" style="font-size:{round(f)}px">{value}</span>
          </span>
        </div>
        <div class="relative rounded-sm overflow-hidden ring-1 {ring} bg-slate-800 shrink-0" style="width:{jacket}px;height:{jacket}px">
          <img src="{jacket_url(c)}" alt="" class="w-full h-full object-cover" onerror="this.style.opacity=0">
          <span class="absolute top-0 left-0 font-black leading-none px-[0.3em] py-[0.15em] rounded-br-sm {badge}"
            style="font-size:{f * 0.75:.1f}px">{c["diff"]}</span>
          {f'''<span class="new-badge absolute top-0 right-0 font-black leading-none px-[0.3em] py-[0.15em] rounded-bl-sm {NEW_STYLE}"
            style="font-size:{f * NEW_FS:.1f}px">NEW</span>''' if new else ""}
          {jacket_bottom("", lamp, score_bar(main, rank, bar_fs))}
        </div>
      </div>
      <div class="truncate text-slate-200 leading-tight mt-px ml-auto" style="width:{jacket}px;font-size:{f * TITLE_FS:.1f}px">{html.escape(c["title"])}</div>
    </div>"""


def fill_grid(grid, width, height):
    """grid に今の枠のカードを並べる。戻り値は並べた曲数"""
    name = state["frame"]
    frame = frames[name]
    cols, row_h, f, jacket = display_layout(width, height)
    grid.style.gridTemplateColumns = f"repeat({cols}, minmax(0, 1fr))"
    grid.style.gridAutoRows = f"{row_h:.1f}px"
    updated = frames["updated"][name]
    grid.innerHTML = "".join(display_card(charts[key], i, fmt(val), records[key], f, jacket, name == "plat",
                                          key in updated)
                             for i, (key, val) in enumerate(frame, 1))
    # Tailwind CDNのスタイル生成を待ってから測る
    window.setTimeout(create_once_callable(lambda *_: fit_score_bars(grid)), 80)


# ---------- 枠タブ ----------

@on_show("frames")
def render_frames():
    grid = el("frame-grid")
    if state["frame"] == "cand":
        if grid.clientWidth:
            fill_candidates(grid, grid.clientWidth)
        return
    if not frames[state["frame"]]:
        grid.style.gridTemplateColumns = ""
        grid.innerHTML = """
        <div class="glass-card rounded-2xl p-8 text-center text-sm text-slate-400">
          まだ記録がありません。<br>検索タブから曲を登録しましょう。
        </div>"""
        return
    # 高さは制限せずスクロールさせ、カードの大きさは横幅で決める
    # （タブが非表示で幅が測れないときは、枠タブを開いたときに描き直す）
    if grid.clientWidth:
        fill_grid(grid, grid.clientWidth, math.inf)


# ---------- 候補曲 ----------

CAND_SECTIONS = (("best", "ベ枠"), ("new", "新曲枠"), ("plat", "P枠"))


def fill_candidates(grid, width):
    """ベ枠・新曲枠・P枠それぞれの候補を10曲ずつ、枠と同じカードで並べる"""
    cols, row_h, f, jacket = display_layout(width, math.inf)
    grid.style.gridTemplateColumns = ""
    grid.style.gridAutoRows = ""
    found = all_candidates(charts, records, frames, new_versions)
    sections = []
    for name, label in CAND_SECTIONS:
        plat = name == "plat"
        size = FRAME_META[name][1]
        frame = frames[name]
        if len(frame) < size:
            body = f'<div class="text-xs text-slate-500 px-3 py-2">{label}がまだ埋まっていません（{len(frame)}/{size}）</div>'
        elif not found[name]:
            body = f'<div class="text-xs text-slate-500 px-3 py-2">入りそうな譜面がありません</div>'
        else:
            cards = []
            for i, (key, need) in enumerate(found[name], 1):
                rec = records[key]
                if plat:
                    value, value_label = f"★{need}", "目標"
                else:
                    # 欄が狭いため桁区切りは付けない（"+1,460" だとジャケットに掛かる）
                    value, value_label = f"+{need - rec['score']}", "あと"
                cards.append(display_card(charts[key], i, value, rec, f, jacket, plat, value_label=value_label))
            body = (f'<div class="grid gap-1" style="grid-template-columns:repeat({cols}, minmax(0, 1fr));'
                    f'grid-auto-rows:{row_h:.1f}px">{"".join(cards)}</div>')
        # 枠の最下位（これを超えると入る）を見出しに添える
        border = f"ボーダー {fmt(frame[-1][1])}" if len(frame) >= size else ""
        sections.append(f"""
        <div class="mb-3">
          <div class="flex items-baseline justify-between px-3 mb-1">
            <span class="text-sm font-bold text-slate-200">{label}の候補</span>
            <span class="text-[11px] font-mono text-slate-400">{border}</span>
          </div>
          {body}
        </div>""")
    grid.innerHTML = "".join(sections)
    window.setTimeout(create_once_callable(lambda *_: fit_score_bars(grid)), 80)


# ---------- 画像保存 ----------

def snap_header(current=None):
    """画像の上部（レートと各枠の値）。current の枠の箱を強調する"""
    return {
        "rating": fmt(frames["total"]), "tier": rating_tier(frames["total"]),
        "stats": [(label, f"{len(frames[key])}/{FRAME_META[key][1]}", f"{floor4(value):.4f}", key == current)
                  for key, label, value in stats_items()],
    }


async def show_snap(make_canvas, name):
    """make_canvas() で描いた画像をプレビューに出し、共有・保存できるようにする"""
    toast("画像を作成中…")
    try:
        canvas = await make_canvas()
        url = canvas.toDataURL("image/png")
        blob = await (await window.fetch(url)).blob()
    except Exception as e:
        toast(f"画像を作成できませんでした：{e}", error=True)
        return
    state["snap_file"] = window.File.new(to_js([blob]), f"ongeki_{name}_{today_str()}.png",
                                         js_obj({"type": "image/png"}))
    el("snap-img").src = url
    el("snap-modal").classList.remove("hidden")


@when("click", "#snap-save")
async def on_snap_save(event):
    # グラフタブではグラフを、それ以外では今選んでいる枠を保存する
    if state["tab"] == "graph":
        if not state["chart_points"]:
            toast("まだレートの記録がありません", error=True)
            return
        await show_snap(lambda: graph_snapshot(snap_header()), "graph")
        return
    name = state["frame"]
    if name == "cand":
        toast("候補曲は画像で保存できません", error=True)
        return
    if not frames[name]:
        toast("この枠にはまだ曲がありません", error=True)
        return
    plat = name == "plat"
    cards = []
    for i, (key, val) in enumerate(frames[name], 1):
        c, rec = charts[key], records[key]
        score = rec.get("score", 0)
        cards.append({
            "no": i, "title": c["title"], "diff": c["diff"], "const": c["const"], "value": fmt(val),
            "score": score, "rank": get_rank(score) if score else "",
            "medals": [] if plat else lamp_medals(rec),
            "new": key in frames["updated"][name],
            "stars": rec.get("star", 0) if plat else None,
            "jacket": jacket_url(c),
        })
    footer = f"{FRAME_META[name][0]} · {today_str()}"
    await show_snap(lambda: snapshot.render(cards, snap_header(name), footer), name)


@when("click", "#snap-close")
def on_snap_close(event):
    el("snap-modal").classList.add("hidden")


@when("click", "#snap-share")
def on_snap_share(event):
    file = state.get("snap_file")
    if file is not None:
        share_or_download(file, el("snap-img").src,
                          lambda: toast("共有できませんでした。画像を長押しして保存してください", error=True))
