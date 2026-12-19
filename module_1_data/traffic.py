"""Check the published schedule and clean one speed file at a time."""

from collections import Counter
from datetime import date, timedelta

import numpy as np
import pandas as pd


def schedule(part):
    periods = []
    for hour in [3, 8, 12, 17, 21]:
        for start in range(hour * 60, hour * 60 + 120, 2):
            end = start + 2
            periods.append(f"{start//60:02}:{start%60:02}-{end//60:02}:{end%60:02}")
    return periods[part * 150:(part + 1) * 150]


def inventory(folder, sample):
    files = []
    for offset in range(1 if sample else 45):
        day = date(2015, 6, 1) + timedelta(days=offset)
        for part in [0, 1]:
            name = f"speed[{day.month}{day.day:02}]_[{part}].csv"
            files.append((folder / name, day, part))
    expected = {"link.csv"} | {path.name for path, _, _ in files}
    actual = {p.name for p in folder.glob("*.csv")}
    if actual != expected:
        raise ValueError(f"{folder}: missing {sorted(expected-actual)}, "
                         f"unexpected {sorted(actual-expected)}")
    return files


def clean_file(path, day, part, roads, links, chunk_size):
    periods = pd.Index(schedule(part))
    # One cell per scheduled period and original link, shared across chunks.
    shape = (len(periods), len(links))
    low = np.full(shape, np.inf)
    high = np.full(shape, -np.inf)
    counts = np.zeros(shape, dtype=int)
    observed = Counter()
    stats = Counter()
    with pd.read_csv(path, encoding="utf-8-sig", chunksize=chunk_size,
                     dtype=str, keep_default_na=False) as chunks:
        for chunk in chunks:
            if not {"Period", "Link", "Speed"} <= set(chunk):
                raise ValueError(f"{path.name}: missing traffic columns")
            labels = chunk.Period.str.strip()
            observed.update(labels.value_counts().to_dict())
            row = periods.get_indexer(labels)
            col = links.get_indexer(pd.to_numeric(chunk.Link, errors="coerce"))
            speed = pd.to_numeric(chunk.Speed, errors="coerce").to_numpy()
            bad_speed = ~np.isfinite(speed) | (speed <= 0)
            stats["rows"] += len(chunk)
            stats["invalid_speed"] += int(bad_speed.sum())
            stats["unknown_link"] += int((col < 0).sum())
            stats["unexpected_period_rows"] += int((row < 0).sum())
            valid = (row >= 0) & (col >= 0) & ~bad_speed
            cells = (row[valid], col[valid])
            np.add.at(counts, cells, 1)
            np.minimum.at(low, cells, speed[valid])
            np.maximum.at(high, cells, speed[valid])

    # Keep a repeated speed once. Discard ambiguous keys with different speeds.
    stats["duplicate_rows"] = int(np.maximum(counts - 1, 0).sum())
    stats["conflicting_keys"] = int((low < high).sum())
    usable = low == high
    coverage = usable.sum(axis=1)
    report = dict(stats, file=path.name, observed_rows=dict(sorted(observed.items())),
                  missing_periods=[p for p in periods if p not in observed],
                  unexpected_periods=sorted(set(observed) - set(periods)),
                  incomplete_periods={p: int(n) for p, n in zip(periods, coverage)
                                      if 0 < n < len(links)},
                  no_valid_links=periods[coverage == 0].tolist())

    selected = links.get_indexer(roads.Link)
    r, c = np.nonzero(usable[:, selected])
    frame = roads.iloc[c][["Link", "distance_km"]].reset_index(drop=True)
    frame["period"] = periods[r]
    frame["timestamp"] = day.isoformat() + " " + frame.period.str[:5]
    frame["hour"] = frame.period.str[:2].astype(int)
    frame["speed_kmh"] = low[r, selected[c]]
    frame["travel_time_min"] = frame.distance_km * 60 / frame.speed_kmh
    if not np.isfinite(frame.travel_time_min).all() or (frame.travel_time_min <= 0).any():
        raise ValueError(f"{path.name}: invalid calculated travel time")
    report["selected_rows"] = len(frame)
    return frame, report
