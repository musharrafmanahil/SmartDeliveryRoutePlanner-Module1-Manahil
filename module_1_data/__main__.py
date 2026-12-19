"""Run from the project root with python -m module_1_data sample or full."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .charts import plot_charts
from .roads import load_roads
from .traffic import clean_file, inventory, schedule


def june3_mismatch(report):
    """Only the documented first-half file containing the entire second schedule."""
    return (report["file"] == "speed[603]_[0].csv"
            and report["rows"] == 891_450
            and report["selected_rows"] == 0
            and report["missing_periods"] == schedule(0)
            and report["unexpected_periods"] == schedule(1))


def prepare(root, mode, chunk_size=100_000):
    sample = mode == "sample"
    source = root / ("sample" if sample else "raw")
    files = inventory(source, sample)
    roads, links = load_roads(source / "link.csv")
    output = root / "processed" / mode
    output.mkdir(parents=True, exist_ok=True)
    reports = []
    total = 0

    # Publish results only after the complete run and charts succeed.
    with TemporaryDirectory(dir=output) as temp:
        folder = Path(temp)
        roads.to_csv(folder / "roads.csv", index=False)

        for i, (path, day, part) in enumerate(files):
            frame, report = clean_file(
                path, day, part, roads, links, chunk_size
            )
            report["date"] = day.isoformat()
            reports.append(report)

            if mode == "full" and june3_mismatch(report):
                report["excluded_reason"] = (
                    "All 150 first-half periods missing; only second-half periods present"
                )
                print(
                    f"WARNING: Excluded {path.name}. {report['excluded_reason']}. "
                    "No replacement observations. June 3 speeds are not independently verified."
                )
                continue

            total += len(frame)
            frame.to_csv(
                folder / "traffic.csv",
                mode="a",
                header=i == 0,
                index=False
            )
            print(
                f"{path.name}: {len(frame)} selected, "
                f"{len(report['missing_periods'])} missing periods, "
                f"{len(report['unexpected_periods'])} unexpected, "
                f"{len(report['incomplete_periods'])} partial"
            )

        retained = [r for r in reports if "excluded_reason" not in r]

        # Calculate traffic coverage separately for each calendar day.
        daily_coverage = {}

        for report in reports:
            day = report["date"]

            if day not in daily_coverage:
                daily_coverage[day] = {
                    "expected_periods": 300,
                    "periods_with_valid_links": 0
                }

            # Excluded files contribute no valid periods.
            if "excluded_reason" not in report:
                daily_coverage[day]["periods_with_valid_links"] += (
                    150 - len(report["no_valid_links"])
                )

        for day_summary in daily_coverage.values():
            expected = day_summary["expected_periods"]
            valid = day_summary["periods_with_valid_links"]

            day_summary["uncovered_periods"] = expected - valid
            day_summary["coverage_percent"] = round(
                valid / expected * 100, 2
            )

        coverage = dict(
            expected_files=len(files),
            retained_files=len(retained),
            expected_periods=150 * len(files),
            periods_with_valid_links=sum(
                150 - len(r["no_valid_links"]) for r in retained
            ),
            daily=daily_coverage
        )

        summary = dict(
            mode=mode,
            original_links=len(links),
            selected_links=len(roads),
            selected_rows=total,
            coverage=coverage,
            files=reports
        )

        summary_path = folder / "validation.json"
        summary_path.write_text(
            json.dumps(summary, indent=2),
            encoding="utf-8"
        )

        if total < 300 or any(r["selected_rows"] == 0 for r in retained):
            summary_path.replace(output / "failed_validation.json")
            raise ValueError(
                "Need 300 observations and usable data in every retained file. "
                "See failed_validation.json. Prior outputs unchanged."
            )

        plot_charts(folder, mode)

        for result in folder.iterdir():
            result.replace(output / result.name)

    print(
        f"{mode}: {total:,} observations saved to {output}. "
        "Review validation.json."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["sample", "full"])
    args = parser.parse_args()

    try:
        prepare(Path("data"), args.mode)
    except (OSError, ValueError) as error:
        parser.error(str(error))