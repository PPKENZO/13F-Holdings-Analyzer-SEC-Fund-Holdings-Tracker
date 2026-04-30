from __future__ import annotations

from datetime import datetime

import pandas as pd
from selenium.webdriver.support.ui import WebDriverWait

from .config import AppConfig
from .sec_scraper import analyze_single_fund, create_driver


def _progress_bar(current: int, total: int, width: int = 30) -> str:
    if total <= 0:
        return "[" + ("#" * width) + "]"
    filled = round(width * current / total)
    return "[" + ("#" * filled) + ("-" * (width - filled)) + "]"


def run_batch(config: AppConfig, funds: list[str]) -> None:
    # Ensure the output folder exists before Selenium starts doing slower work.
    config.fund_reports_folder.mkdir(parents=True, exist_ok=True)
    total = len(funds)

    # Print a compact run header so long batch runs are easy to audit later.
    print("=" * 70)
    print("  13F holdings batch analyzer")
    print(f"  Funds: {total}")
    print(f"  Output: {config.fund_reports_folder}")
    print(f"  Step by step: {'on' if config.step_by_step else 'off'}")
    print(f"  Start: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    for i, name in enumerate(funds, 1):
        print(f"  {i:3d}. {name}")

    if config.step_by_step:
        input("\nPress Enter to start...")

    # Reuse a single browser session for the whole batch. Starting a browser for
    # every fund is much slower and tends to trigger more SEC page popups.
    print("\nStarting browser...")
    driver = create_driver(config.browser)
    wait = WebDriverWait(driver, config.wait_seconds)
    results = []
    skip_next = False

    try:
        for i, fund_name in enumerate(funds, 1):
            # In step-by-step mode the user can choose to skip exactly one fund.
            if skip_next:
                print(f"\nSkipping [{i}/{total}] {fund_name}")
                skip_next = False
                continue

            print(f"\n  {_progress_bar(i - 1, total)} Starting {i}/{total}")
            print(f"\n\n{'#' * 70}")
            print(f"  [{i}/{total}] {fund_name}")
            print(f"{'#' * 70}")

            success, message = analyze_single_fund(driver, wait, fund_name, config)
            # Store one summary row per fund; this becomes the final Excel report.
            results.append(
                {
                    "Index": i,
                    "Fund": fund_name,
                    "Status": "OK" if success else "FAILED",
                    "Message": message,
                    "Time": datetime.now().strftime("%H:%M:%S"),
                }
            )

            done = len([r for r in results if r["Status"] == "OK"])
            failed = len([r for r in results if r["Status"] == "FAILED"])
            percent = i / total * 100 if total else 100
            print(
                f"\n  Progress: {_progress_bar(i, total)} "
                f"{i}/{total} ({percent:.1f}%) | success: {done} | failed: {failed}"
            )

            if config.step_by_step and i < total:
                user_input = input("\n  Enter=continue, q=quit, s=skip next: ").strip().lower()
                if user_input == "q":
                    print("\nUser stopped.")
                    break
                if user_input == "s":
                    skip_next = True
    finally:
        # Always close Selenium, even if a fund fails halfway through scraping.
        try:
            driver.quit()
        except Exception:
            pass

    print(f"\n\n{'=' * 70}")
    print("  Batch analysis complete")
    print(f"{'=' * 70}")

    results_df = pd.DataFrame(results)
    if not results_df.empty:
        print(f"\n{results_df.to_string(index=False)}")
    # Save the batch-level status file next to the individual fund workbooks.
    summary_path = config.fund_reports_folder / "_summary_report.xlsx"
    results_df.to_excel(summary_path, index=False)
    print(f"\nSummary report: {summary_path}")

    success_count = len([r for r in results if r["Status"] == "OK"])
    fail_count = len([r for r in results if r["Status"] == "FAILED"])
    print(f"Final stats: total={len(results)}, success={success_count}, failed={fail_count}")

    if fail_count > 0:
        print("\nFailed funds:")
        for r in results:
            if r["Status"] == "FAILED":
                print(f"  - {r['Fund']}: {r['Message']}")

    print(f"\nAll done. Reports saved to: {config.fund_reports_folder}")
