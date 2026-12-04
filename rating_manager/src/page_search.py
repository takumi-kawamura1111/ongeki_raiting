"""検索タブ（定数表）"""
import html

from pyodide.ffi import create_once_callable, create_proxy
from pyscript import document, when, window

from dom import el, js_obj, normalize, set_active
from parts import (DIFF_STYLE, MEDAL_OVERLAP, MEDAL_SIZE, SCORE_BAR_EM, fit_score_bars, jacket_bottom, jacket_url,
                   lamp_badge, lamp_fs, lamp_medals,
                   score_bar, score_text)
from rating import get_rank
from search_filter import LAMP_FILTERS, passes
from store import charts, records, save_tags, state, tags, version_label, versions
from tabs import on_show

SEARCH_CHUNK = 180       # 一度に足すカード数（6列×30行）
SEARCH_PRELOAD = 1200    # 画面の下端からこの距離(px)以内に未表示の領域が来たら続きを描く
GROUP_GAP = "col-span-6 h-1"  # 定数ごとの間に入れる空き（グリッドの gap と合わせて 12px）


def parse_float(id_):
    try:
        return float(el(id_).value)
    except ValueError:
        return None


@on_show("search")
def render_search():
    q = normalize(el("search-q").value.strip())
    diff = state["diff"]
    lo, hi = parse_float("const-min"), parse_float("const-max")
    lamps, vers = state["filter_lamps"], state["filter_versions"]
    # ボーナストラックはレート対象外なので出さない
    hits = [c for c in charts.values()
            if not c["is_bonus"]
            and (diff == "ALL" or c["diff"] == diff)
            and (lo is None or c["const"] >= lo)
            and (hi is None or c["const"] <= hi)
            and (not q or q in c["search"])
            and (not state["tag_only"] or c["key"] in tags)
            and passes(c, records.get(c["key"], {}), lamps, vers)]

    def score_and_star(c):
        rec = records.get(c["key"], {})
        return rec.get("score", 0), rec.get("star", 0)

    sort = el("search-sort").value
    if sort == "new":
        hits.sort(key=lambda c: (c["release_unix"], c["const"]), reverse=True)
    else:
        # 同じ定数の中ではスコアが高い順、同点なら★が多い順（未登録は後ろ）
        hits.sort(key=lambda c: (c["const"], *score_and_star(c)), reverse=True)

    grid = el("search-grid")
    card_w = (grid.clientWidth - 4 * 5) / 6 if grid.clientWidth else 56
    bar_fs = card_w / SCORE_BAR_EM

    el("search-info").textContent = f"{len(hits)}件"
    render_tag_bar()
    cards = []
    group = None
    for c in hits:
        # 定数順のときは定数ごとに見出しを入れる（見出しは必ず行頭から）
        if sort == "const" and c["const"] != group:
            if group is not None:
                cards.append(f'<div class="{GROUP_GAP}"></div>')  # 定数の区切りを見やすくする
            group = c["const"]
            cards.append('<div class="col-start-1 aspect-square flex items-center justify-center rounded-sm '
                         f'bg-slate-100 text-slate-900 font-black font-mono text-[15px]">{group:.1f}</div>')
        cards.append(search_card(c, records.get(c["key"], {}), diff == "ALL", bar_fs))
    if not cards:
        state["search_rest"] = []
        grid.innerHTML = '<div class="col-span-6 text-center text-sm text-slate-500 py-8">該当する譜面がありません</div>'
        return
    # 全件（約3500譜面）を一度に描くと重いため、最初は一部だけ描き、スクロールに合わせて足していく
    grid.innerHTML = ""
    state["search_rest"] = cards
    # 入力画面から戻ったときは、元のスクロール位置まで先に描いておく
    append_search_cards(reach=state.get("scroll_to", 0))


def append_search_cards(*_, reach=0):
    """続きのカードを、画面の下端の少し先（reach px だけ下にスクロールする場合はその分も）まで埋まるだけ足す"""
    grid, more = el("search-grid"), el("search-more")
    added = False
    # 検索タブが非表示のときは位置が測れないため描かない（タブを開いたときに描き直される）
    while state.get("search_rest") and state["tab"] == "search" \
            and more.getBoundingClientRect().top < window.innerHeight + SEARCH_PRELOAD + reach:
        chunk, state["search_rest"] = state["search_rest"][:SEARCH_CHUNK], state["search_rest"][SEARCH_CHUNK:]
        grid.insertAdjacentHTML("beforeend", "".join(chunk))
        added = True
    if added:
        window.setTimeout(create_once_callable(lambda *_: fit_score_bars(grid)), 80)


window.addEventListener("scroll", create_proxy(append_search_cards), js_obj({"passive": True}))


def search_card(c, rec, show_diff, bar_fs):
    """検索結果の小さいカード。定数未確定の譜面は点線枠"""
    ring, badge = DIFF_STYLE[c["diff"]]
    frame = "border-2 border-dashed border-amber-400" if c["is_unknown"] else f"ring-1 {ring}"
    score = rec.get("score", 0)
    bar = score_bar(score_text(score), get_rank(score), bar_fs) if score else ""
    lamp = lamp_badge(rec, lamp_fs(bar_fs))
    # P枠の★：スコアの帯のすぐ上の左（スコア未登録なら下端）に出す
    star = rec.get("star", 0)
    stars = ""
    if star:
        text = "★" * min(star, 5) + ('<span class="text-white"> 虹</span>' if star == 6 else "")
        stars = (f'<span class="px-[0.25em] rounded-r-sm bg-black/80 text-yellow-300 '
                 f'leading-tight whitespace-nowrap" style="font-size:{star_fs(star, rec, bar_fs):.1f}px">{text}</span>')
    diff_html = (f'<span class="absolute top-0 left-0 text-[7px] font-black px-0.5 rounded-br-sm {badge}">{c["diff"]}</span>'
                 if show_diff else "")
    # スコアも★も未登録（未プレイ）の譜面はジャケットを暗くして、プレイ済みと見分けやすくする
    played = score or rec.get("star", 0)
    dim = "" if played else "brightness-[0.4] saturate-[0.6]"
    title_color = "text-slate-200" if played else "text-slate-500"
    tagged = "tagged" if c["key"] in tags else ""  # 枠線と目印は index.html の CSS
    return f"""<button data-key="{c['key']}" class="jacket-card {tagged} min-w-0 text-left">
      <div class="relative aspect-square rounded-sm overflow-hidden bg-slate-800 {frame}">
        <img loading="lazy" src="{jacket_url(c)}" alt="" class="w-full h-full object-cover {dim}" onerror="this.style.opacity=0">
        {diff_html}{jacket_bottom(stars, lamp, bar)}
      </div>
      <div class="truncate text-[8px] leading-tight {title_color} mt-px">{html.escape(c['title'])}</div>
    </button>"""


def star_fs(star, rec, bar_fs):
    """★の文字サイズ。同じ段の右にあるランプのメダルとぶつからない大きさまで小さくする"""
    fs = max(6.0, bar_fs * 0.85)
    n = len(lamp_medals(rec))
    if not n:
        return fs
    medal_w = lamp_fs(bar_fs) * MEDAL_SIZE * (n - (n - 1) * MEDAL_OVERLAP)
    glyphs = min(star, 5) + (1.5 if star == 6 else 0) + 0.5  # ★の数（虹は文字の分）と左右の余白
    room = bar_fs * SCORE_BAR_EM - medal_w - 2  # カードの幅からメダルと少しの隙間を除いた分
    return min(fs, room / glyphs)


@when("click", ".diff-chip")
def on_diff_chip(event):
    state["diff"] = event.currentTarget.getAttribute("data-diff")
    set_active(".diff-chip", "data-diff", state["diff"])
    render_search()


@when("input", "#search-q, #const-min, #const-max")
def on_search_input(event):
    render_search()


@when("change", "#search-sort")
def on_search_sort(event):
    render_search()


# ---------- 絞り込み ----------

state.setdefault("filter_lamps", set())
state.setdefault("filter_versions", set())


def filter_item(cls, value, label, checked):
    return f"""<label class="flex items-center gap-2 p-2 rounded-lg bg-slate-900/60 border border-slate-800 text-xs cursor-pointer">
      <input type="checkbox" class="{cls} w-4 h-4 accent-cyan-400" value="{html.escape(value)}" {"checked" if checked else ""}>
      <span class="leading-tight">{html.escape(label)}</span>
    </label>"""


def render_filters():
    lamps, vers = state["filter_lamps"], state["filter_versions"]
    el("filter-lamp").innerHTML = "".join(
        filter_item("lamp-cb", v, label, v in lamps) for v, label, _ in LAMP_FILTERS)
    el("filter-version").innerHTML = "".join(
        filter_item("ver-cb", v, version_label(v), v in vers) for v in reversed(versions))
    render_filter_count()


def render_filter_count():
    n = len(state["filter_lamps"]) + len(state["filter_versions"])
    el("filter-count").textContent = str(n)
    el("filter-count").classList.toggle("hidden", not n)


@when("click", "#filter-toggle")
def on_filter_toggle(event):
    panel = el("filter-panel")
    opening = panel.classList.contains("hidden")
    if opening:
        render_filters()
    panel.classList.toggle("hidden", not opening)
    el("filter-caret").classList.toggle("rotate-180", opening)


@when("click", ".filter-tab")
def on_filter_tab(event):
    tab = event.currentTarget.getAttribute("data-ftab")
    set_active(".filter-tab", "data-ftab", tab)
    el("filter-lamp").classList.toggle("hidden", tab != "lamp")
    el("filter-version").classList.toggle("hidden", tab != "version")


@when("change", "#filter-lamp, #filter-version")
def on_filter_change(event):
    for cls, key in (("lamp-cb", "filter_lamps"), ("ver-cb", "filter_versions")):
        state[key] = {cb.value for cb in document.querySelectorAll(f".{cls}") if cb.checked}
    render_filter_count()  # 描き直すとバージョン一覧のスクロール位置が戻るため、件数だけ更新する
    render_search()


@when("click", "#filter-clear")
def on_filter_clear(event):
    state["filter_lamps"], state["filter_versions"] = set(), set()
    render_filters()
    render_search()


# ---------- タグ（今日やる曲などの目印） ----------

def render_tag_bar():
    if el("tag-count") is None:
        return  # 更新直後に古い index.html が残っている端末でも、曲の一覧は出す
    n = sum(key in charts for key in tags)
    el("tag-count").textContent = str(n)
    el("tag-mode").classList.toggle("active", state["tag_mode"])
    el("tag-only").classList.toggle("active", state["tag_only"])
    el("tag-clear").classList.toggle("hidden", not n)
    el("tag-done").classList.toggle("hidden", not state["tag_mode"])


@when("click", "#tag-mode, #tag-done")
def on_tag_mode(event):
    state["tag_mode"] = not state["tag_mode"]
    render_tag_bar()


@when("click", "#tag-only")
def on_tag_only(event):
    state["tag_only"] = not state["tag_only"]
    render_search()


@when("click", "#tag-clear")
def on_tag_clear(event):
    if window.confirm("全てのタグを外しますか？"):
        tags.clear()
        save_tags()
        state["tag_only"] = False
        render_search()


@when("click", "#search-grid")
def on_tag_card(event):
    card = event.target.closest("[data-key]")
    if not state["tag_mode"] or not card:
        return
    key = card.getAttribute("data-key")
    tags.symmetric_difference_update({key})
    save_tags()
    # 描き直すとスクロール位置がずれるため、押したカードの見た目だけ変える
    card.classList.toggle("tagged", key in tags)
    render_tag_bar()
