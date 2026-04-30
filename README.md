# 13F Holdings Analyzer: SEC Fund Holdings Tracker

One-click Windows tool for downloading SEC EDGAR 13F-HR holdings reports, comparing recent fund portfolio changes, and generating cross-fund Excel summaries and charts.

## Easiest Way To Run

1. Install Python 3.10 or newer.
2. Edit `config/funds.txt` if you want to change the fund list.
3. Double-click:

```text
RUN_ANALYZER_DOUBLE_CLICK.bat
```

The window will:

- install missing Python packages on first run
- fetch every fund listed in `config/funds.txt`
- skip funds that fail and continue with the next fund
- show progress like `Progress: [#####-----] 12/107`
- run the cross-fund analysis after fetching
- stay open at the end so you can read the final status

## Output

Single-fund Excel reports:

```text
reports/fund_reports/
```

Cross-fund charts and summary files:

```text
reports/institutional_analysis/
```

## Fund List

Edit:

```text
config/funds.txt
```

Use one fund per line. Blank lines and lines starting with `#` are ignored.

## Settings

Edit:

```text
config/settings.json
```

Common options:

- `browser`: `edge` or `chrome`
- `step_by_step`: keep this `false` for unattended full runs
- `date_range`: SEC search date range, currently `1y`
- `top_n`: number of stocks shown in summary charts

## Command Line Usage

Fetch all funds only:

```powershell
$env:PYTHONPATH = ".\src"
py -m holdings_analyzer.cli fetch
```

Summarize existing fund reports only:

```powershell
$env:PYTHONPATH = ".\src"
py -m holdings_analyzer.cli summarize
```

Fetch then summarize:

```powershell
$env:PYTHONPATH = ".\src"
py -m holdings_analyzer.cli all
```

## Notes

- Selenium opens a real browser window.
- Microsoft Edge is the default browser. Chrome is also supported if you set `"browser": "chrome"` in `config/settings.json`.
- SEC pages can change. If search fields stop working, update the selectors in `src/holdings_analyzer/sec_scraper.py`.
- Runtime outputs in `reports/` are ignored by Git.
