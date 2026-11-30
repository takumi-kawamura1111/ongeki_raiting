"""candidates.py のテスト"""
import unittest

from candidates import plat_candidates, score_candidates, score_needed
from rating import BEST_FRAME_SIZE, PLAT_FRAME_SIZE, compute_frames, single_rating


def chart(const, version="old"):
    return {"const": const, "version": version, "is_bonus": 0}


class TestScoreNeeded(unittest.TestCase):
    def test_smallest_score_over_border(self):
        rec = {"fb": 1}
        need = score_needed(14.0, rec, 16.0)
        self.assertGreater(single_rating(14.0, {**rec, "score": need}), 16.0)
        self.assertLessEqual(single_rating(14.0, {**rec, "score": need - 1}), 16.0)

    def test_unreachable(self):
        self.assertIsNone(score_needed(13.0, {}, 16.0))  # 理論値でも 15.35


class TestCandidates(unittest.TestCase):
    def setUp(self):
        # 枠を 15.0 の SSS+ ちょうど（17.05）で埋め、外に候補を置く
        self.charts = {f"f{i}": chart(15.0) for i in range(BEST_FRAME_SIZE)}
        self.records = {k: {"score": 1007500} for k in self.charts}
        self.charts.update(near=chart(15.0), far=chart(15.0), low=chart(13.0), new=chart(15.5, "new"),
                           unplayed=chart(15.5))
        self.records.update(near={"score": 1007000}, far={"score": 1000000}, low={"score": 1009000},
                            new={"score": 1000000})

    def test_best_order_and_filters(self):
        frames = compute_frames(self.charts, self.records, {"new"})
        got = score_candidates(self.charts, self.records, frames["best"], BEST_FRAME_SIZE, False, {"new"})
        self.assertEqual([k for k, _ in got], ["near", "far"])  # 13.0 は届かない、新曲・未プレイは対象外
        self.assertEqual(got[0][1], 1007510)

    def test_not_full_frame(self):
        frames = compute_frames(self.charts, {"near": {"score": 1007000}}, set())
        self.assertEqual(score_candidates(self.charts, {}, frames["best"], BEST_FRAME_SIZE, False, set()), [])

    def test_plat(self):
        charts = {f"f{i}": chart(13.0) for i in range(PLAT_FRAME_SIZE)}
        records = {k: {"star": 5, "score": 1} for k in charts}
        charts.update(one=chart(13.5), two=chart(14.5), never=chart(12.0))
        records.update(one={"star": 4, "score": 1}, two={"star": 2, "score": 1}, never={"star": 4, "score": 1})
        frames = compute_frames(charts, records, set())
        got = plat_candidates(charts, records, frames["plat"])
        self.assertEqual(got, [("one", 5), ("two", 5)])  # 14.5 は ★4 だと 0.841 で届かず、★5 が要る


if __name__ == "__main__":
    unittest.main()
