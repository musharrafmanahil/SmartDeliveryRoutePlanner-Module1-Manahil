
"""Checks using the repository's real June 1 samples."""

import json
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path

import matplotlib.image as image
import numpy as np
import pandas as pd

from module_1_data.__main__ import prepare
from module_1_data.roads import check_connectivity, load_roads
from module_1_data.traffic import clean_file, inventory, schedule

SAMPLE = Path(__file__).resolve().parents[2] / "data" / "sample"


class DataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.roads, cls.links = load_roads(SAMPLE / "link.csv")
        cls.files = inventory(SAMPLE, True)

    def test_network(self):
        nodes = set(self.roads.Node_Start) | set(self.roads.Node_End)
        self.assertEqual((len(nodes), len(self.roads)), (40, 109))
        self.assertFalse(nodes & {61, 115})
        with self.assertRaisesRegex(ValueError, "strongly connected"):
            check_connectivity(self.roads.iloc[:1], nodes)

    def test_schedule(self):
        periods = schedule(0) + schedule(1)
        self.assertEqual(len(set(periods)), 300)
        self.assertEqual(
            periods[::60],
            ["03:00-03:02", "08:00-08:02", "12:00-12:02",
             "17:00-17:02", "21:00-21:02"]
        )
        self.assertEqual(
            periods[149:151],
            ["12:58-13:00", "13:00-13:02"]
        )
        self.assertEqual(periods[-1], "22:58-23:00")

    def test_incomplete_inventory_cannot_run_as_full(self):
        with self.assertRaisesRegex(ValueError, "715"):
            inventory(SAMPLE, False)

    def test_wrong_file_half(self):
        path, day, _ = self.files[0]
        frame, report = clean_file(
            path, day, 1, self.roads, self.links, 4000
        )
        self.assertTrue(frame.empty)
        self.assertEqual(report["unexpected_period_rows"], 10000)

    def test_duplicate_and_conflict_across_chunks(self):
        path, day, part = self.files[0]
        raw = pd.read_csv(path)
        first = raw[raw.Link.isin(self.roads.Link)].iloc[:2]
        other = pd.read_csv(self.files[1][0])

        # Corrupt a copy of a real row with a different published speed.
        conflict = first.iloc[[0]].copy()
        conflict["Speed"] = other.loc[
            other.Link == conflict.Link.iloc[0], "Speed"
        ].iloc[0]

        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / path.name
            pd.concat(
                [first, first.iloc[[1]], conflict]
            ).to_csv(copy, index=False)

            frame, report = clean_file(
                copy, day, part, self.roads, self.links, 2
            )

        self.assertEqual(report["conflicting_keys"], 1)
        self.assertEqual(report["duplicate_rows"], 2)
        self.assertEqual(frame.Link.tolist(), [first.Link.iloc[1]])

    def test_invalid_fields(self):
        path, day, part = self.files[0]
        rows = pd.read_csv(path, nrows=4)
        rows.loc[0, "Speed"] = 0
        rows.loc[1, "Speed"] = np.nan
        rows.loc[2, "Link"] = -1
        rows.loc[3, "Period"] = ""

        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / path.name
            rows.to_csv(copy, index=False)

            frame, report = clean_file(
                copy, day, part, self.roads, self.links, 2
            )

        self.assertTrue(frame.empty)
        self.assertEqual(report["invalid_speed"], 2)
        self.assertEqual(report["unknown_link"], 1)
        self.assertEqual(report["unexpected_period_rows"], 1)

    def test_sample_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(SAMPLE, root / "sample")

            prepare(root, "sample", chunk_size=1500)

            output = root / "processed" / "sample"
            traffic = pd.read_csv(output / "traffic.csv")
            roads = pd.read_csv(output / "roads.csv")
            report = json.loads(
                (output / "validation.json").read_text()
            )

            self.assertEqual(len(roads), 109)
            self.assertEqual(len(traffic), 344)

            # Check the new daily coverage summary.
            self.assertEqual(
                report["coverage"]["daily"]["2015-06-01"]["expected_periods"],
                300
            )
            self.assertEqual(
                report["coverage"]["daily"]["2015-06-01"]["periods_with_valid_links"],
                4
            )
            self.assertEqual(
                report["coverage"]["daily"]["2015-06-01"]["coverage_percent"],
                1.33
            )

            self.assertEqual(
                traffic.groupby("period").size().tolist(),
                [109, 63, 109, 63]
            )
            self.assertTrue(traffic.timestamp.is_monotonic_increasing)
            self.assertFalse(
                traffic.duplicated(["Link", "timestamp"]).any()
            )
            self.assertEqual(
                traffic.timestamp.iloc[0], "2015-06-01 03:00"
            )
            self.assertEqual(traffic.Link.iloc[0], 478)
            self.assertAlmostEqual(
                traffic.distance_km.iloc[0], 0.56833417
            )
            self.assertAlmostEqual(
                traffic.travel_time_min.iloc[0],
                568.33417 * .06 / 30.85
            )

            for item in report["files"]:
                self.assertEqual(len(item["missing_periods"]), 148)
                self.assertEqual(
                    list(item["incomplete_periods"].values()), [4057]
                )
                self.assertEqual(item["unexpected_periods"], [])

            for name in ["hour", "distance", "distribution"]:
                self.assertGreater(
                    image.imread(output / f"{name}.png").std(), 0
                )


class June3Tests(unittest.TestCase):
    """Simulate file reports only. Retained observations come from real samples."""

    def run_reports(self, filename, unexpected):
        from unittest.mock import patch

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.output = root / "processed/full"

        roads, links = load_roads(SAMPLE / "link.csv")
        files = inventory(SAMPLE, True)

        first, second = [
            clean_file(*item, roads, links, 10000)
            for item in files
        ]

        inputs = [
            files[0],
            (Path(filename), date(2015, 6, 3), 0),
            files[1]
        ]

        mismatch = dict(
            file=filename,
            rows=891450,
            selected_rows=0,
            missing_periods=schedule(0),
            unexpected_periods=unexpected,
            incomplete_periods={},
            no_valid_links=schedule(0)
        )

        results = [
            first,
            (first[0].iloc[:0], mismatch),
            second
        ]

        with patch(
            "module_1_data.__main__.inventory",
            return_value=inputs
        ), patch(
            "module_1_data.__main__.load_roads",
            return_value=(roads, links)
        ), patch(
            "module_1_data.__main__.clean_file",
            side_effect=results
        ), patch(
            "module_1_data.__main__.plot_charts"
        ):
            prepare(root, "full")

    def test_exact_mismatch_excluded(self):
        self.run_reports(
            "speed[603]_[0].csv",
            schedule(1)
        )

        report = json.loads(
            (self.output / "validation.json").read_text()
        )

        self.assertEqual(report["coverage"]["retained_files"], 2)
        self.assertEqual(
            report["coverage"]["periods_with_valid_links"], 4
        )

        # The excluded June 3 file must contribute zero valid periods.
        self.assertEqual(
            report["coverage"]["daily"]["2015-06-03"]["periods_with_valid_links"],
            0
        )
        self.assertEqual(
            report["coverage"]["daily"]["2015-06-03"]["coverage_percent"],
            0.0
        )

        self.assertIn("excluded_reason", report["files"][1])
        self.assertEqual(
            report["files"][1]["missing_periods"], schedule(0)
        )
        self.assertNotIn("excluded_reason", report["files"][2])
        self.assertEqual(
            len(pd.read_csv(self.output / "traffic.csv")), 344
        )

    def test_other_zero_row_files_fail(self):
        for name, periods in [
            ("speed[604]_[0].csv", schedule(1)),
            ("speed[603]_[0].csv", schedule(1)[:-1])
        ]:
            with self.subTest(name=name), self.assertRaisesRegex(
                ValueError, "every retained"
            ):
                self.run_reports(name, periods)


if __name__ == "__main__":
    unittest.main()
