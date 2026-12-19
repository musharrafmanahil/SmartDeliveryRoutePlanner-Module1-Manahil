# Module 1 — Data processing and visualization

Run from the repository root with Python 3.12. This module uses pandas,
NumPy and Matplotlib from the root requirements. It needs no other module,
network access or graphical desktop.

## Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m module_1_data sample
.\.venv\Scripts\python.exe -m unittest discover -s module_1_data/tests -v
```

For the complete run, put the original 91 CSVs directly in `data/raw/`.
Use the original names including square brackets. Then run:

```powershell
.\.venv\Scripts\python.exe -m module_1_data full
Get-Content .\data\processed\full\validation.json -Raw
```

## Cloud or Linux

After installing the root requirements in a virtual environment:

```sh
export XDG_CACHE_HOME="$PWD/.cache" MPLCONFIGDIR="$PWD/.cache/mpl"
python -m module_1_data sample
python -m unittest discover -s module_1_data/tests -v
# Only when all original files are present
python -m module_1_data full
```

## Inputs and validation

The [Chengdu paper](https://doi.org/10.1038/s41597-019-0060-3) documents
the [source dataset](https://doi.org/10.6084/m9.figshare.7140209.v4).
Sample mode uses `data/sample/link.csv` and the two June 1 excerpts.
Full mode expects `link.csv` plus `speed[MDD]_[0].csv` and
`speed[MDD]_[1].csv` for each date from June 1 to July 15, 2015.
Missing or extra CSVs stop the run.

- `roads.py` checks identifiers, endpoints, coordinates and positive lengths.
  Exclude nodes 61 and 115 with conflicting coordinates. Select the 40 lowest
  scores for `0.74 × (longitude − 104.05)² + (latitude − 30.67)²`.
  Keep all 109 internal directed links and check connectivity in both directions.
- `traffic.py` reads 100,000 rows at a time. Each file has 150 expected
  two-minute intervals. Build the 300 daily periods starting at 03:00,
  08:00, 12:00, 17:00 and 21:00 for two hours each. Split at 13:00.
  Reject out-of-schedule periods, unknown links and non-finite or non-positive
  speeds. For each link and period, keep equal valid speeds once and discard
  conflicting speeds. Per-file counts, minima and maxima span chunk boundaries.
- `__main__.py` writes one file's selected rows at a time in chronological
  order. It requires at least 300 selected observations and some usable
  selected data in every retained file. A count failure writes `failed_validation.json`
  and leaves previous successful outputs in place. Check the command exit
  status before using outputs.
- `charts.py` reads only hour, distance and travel time from the filtered CSV.
  It uses a hexagonal density plot above 50,000 rows to avoid overplotting.

## June 3 coverage exception

Full mode still requires all 90 speed files. Only `speed[603]_[0].csv` is
excluded when its 891,450 rows yield zero selected rows, all 150 expected
periods are absent and its unexpected labels exactly match the 150 second-half
periods. A corrected file follows normal processing. The two files have
different hashes. Keep `speed[603]_[1].csv` on its own schedule only.
Its speeds have not been independently verified. No rows are relabelled,
merged across files or filled in.

The warning and per-file `excluded_reason` explain the gap. See
`missing_periods` for the labels and `coverage` for file and period totals.
Periods with valid links count any valid original link, including partial
coverage. If the other files validate with complete coverage, expect 89/90
files, 13,350/13,500 periods and 1,455,150 selected rows (109 per period).

## Outputs

Successful runs replace files in `data/processed/sample/` or
`data/processed/full/`. These directories are ignored by Git.

| File | Contents |
| --- | --- |
| `roads.csv` | Unique `Link`, `Node_Start`, `Node_End`, endpoint longitude and latitude, `Length` in metres and `distance_km` |
| `traffic.csv` | `Link`, `distance_km`, `period`, `timestamp` (interval start), `hour`, `speed_kmh`, `travel_time_min` |
| `validation.json` | Per-file observed row counts, missing and unexpected labels, incomplete periods (valid link counts), periods with no valid links, rejection and duplicate counts, selected totals |
| `hour.png`, `distance.png`, `distribution.png` | Mean minutes per observed hour, distance versus minutes, and travel-time histogram |

Join on `Link`. The target is `Length × 0.06 / Speed` in minutes. Published
GPS speed estimates may include imputation. Never use the corresponding
speed as a predictor. No missing periods are filled.

**Review the report even on success.** Period coverage is measured across
the original road table before subset selection. Invalid-field counts can
overlap. Duplicate rows count extra valid records per key, including conflicts.
The sample has 344 selected records from four intervals on one date. Each
excerpt omits 148 periods and ends with 4,057 of 5,943 links. The charts
describe those excerpts only. Check the full report before training, including
whether missing periods or changing road coverage bias hourly averages.

## Export

Copy this directory intact into a new repository with the root
`requirements.txt`, `.gitignore` and the three permitted sample CSVs under
`data/sample/`. Preserve the source citation. Run the commands above from
the new root. Keep raw and generated files local. Other modules only need
the documented CSV outputs.
