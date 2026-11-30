"""候補曲：枠に入っていないが、あと少しで入りそうな譜面（DOM非依存）

ベ枠・新曲枠: 今のランプのまま枠の最下位を超えるのに要るスコアを求め、今のスコアとの差が小さい順。
P枠: 枠の最下位を超えるのに要る★の数を求め、上げる★の数が少ない順（同じなら入ったときの値が高い順）。
どれもプレイ済みの譜面だけを対象にする（未プレイの譜面は近いかどうか判断できないため）。
"""
from rating import (BEST_FRAME_SIZE, NEW_FRAME_SIZE, PLAT_FRAME_SIZE, calc_lamp_bonus, calc_score_rating,
                    floor3, frame_border, plat_rating)

CANDIDATE_COUNT = 10
MAX_SCORE = 1010000


def score_needed(const: float, rec: dict, border: float):
    """今のランプのまま、単曲値が border を超える最小のスコア（理論値でも超えなければ None）"""
    bonus = calc_lamp_bonus(rec)

    def value(s):
        return floor3(calc_score_rating(const, s) + bonus)

    if value(MAX_SCORE) <= border:
        return None
    lo, hi = 0, MAX_SCORE  # value(hi) > border を保ったまま二分探索（スコアに対して値は単調に増える）
    while lo < hi:
        mid = (lo + hi) // 2
        if value(mid) > border:
            hi = mid
        else:
            lo = mid + 1
    return lo


def score_candidates(charts: dict, records: dict, frame: list, size: int, in_new: bool, new_versions: set):
    """ベ枠（in_new=False）・新曲枠（in_new=True）の候補。[(key, 要るスコア)] を近い順に"""
    if len(frame) < size:
        return []  # 枠が埋まっていなければ、プレイ済みの譜面はもう全て入っている
    border, inside = frame_border(frame, size), {k for k, _ in frame}
    found = []
    for key, rec in records.items():
        c = charts.get(key)
        score = rec.get("score", 0)
        if c is None or c["is_bonus"] or key in inside or not score or (c["version"] in new_versions) != in_new:
            continue
        need = score_needed(c["const"], rec, border)
        if need is not None and need > score:
            found.append((need - score, -c["const"], key, need))
    found.sort()
    return [(key, need) for _, _, key, need in found[:CANDIDATE_COUNT]]


def plat_candidates(charts: dict, records: dict, frame: list):
    """P枠の候補。[(key, 入るのに要る★の数)] を近い順に"""
    if len(frame) < PLAT_FRAME_SIZE:
        return []
    border, inside = frame_border(frame, PLAT_FRAME_SIZE), {k for k, _ in frame}
    found = []
    for key, rec in records.items():
        c = charts.get(key)
        star = min(rec.get("star", 0), 5)
        if c is None or c["is_bonus"] or key in inside or not (rec.get("score") or star):
            continue
        need = next((s for s in range(star + 1, 6) if plat_rating(c["const"], s) > border), None)
        if need is not None:
            found.append((need - star, -plat_rating(c["const"], need), key, need))
    found.sort()
    return [(key, need) for _, _, key, need in found[:CANDIDATE_COUNT]]


def all_candidates(charts: dict, records: dict, frames: dict, new_versions: set) -> dict:
    return {
        "best": score_candidates(charts, records, frames["best"], BEST_FRAME_SIZE, False, new_versions),
        "new": score_candidates(charts, records, frames["new"], NEW_FRAME_SIZE, True, new_versions),
        "plat": plat_candidates(charts, records, frames["plat"]),
    }
