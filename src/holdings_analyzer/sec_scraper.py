from __future__ import annotations

import re
import time
from io import StringIO
from pathlib import Path

import pandas as pd
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

from .config import AppConfig


REPORTS_TO_FETCH = 4


def create_driver(browser: str):
    if browser == "chrome":
        return webdriver.Chrome()
    if browser == "edge":
        return webdriver.Edge()
    raise ValueError(f"Unsupported browser: {browser}. Use 'edge' or 'chrome'.")


def safe_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]+', "_", name)
    cleaned = re.sub(r"\s+", "_", cleaned.strip())
    return cleaned.replace(".", "")


def close_feedback_popup(driver) -> bool:
    closed = False

    iframes = driver.find_elements(By.TAG_NAME, "iframe")
    for iframe in iframes:
        try:
            driver.switch_to.frame(iframe)
            for selector in [
                "//a[contains(text(), 'No thanks')]",
                "//button[contains(text(), 'No thanks')]",
                "//button[@aria-label='Close']",
                "//button[contains(@class, 'close')]",
                "//*[@role='button' and contains(@aria-label, 'lose')]",
            ]:
                try:
                    btn = driver.find_element(By.XPATH, selector)
                    if btn.is_displayed():
                        btn.click()
                        closed = True
                        time.sleep(0.3)
                        break
                except Exception:
                    continue
        except Exception:
            pass
        finally:
            driver.switch_to.default_content()
        if closed:
            break

    if not closed:
        for selector in [
            "//a[contains(text(), 'No thanks')]",
            "//button[contains(text(), 'No thanks')]",
            "//button[@aria-label='Close']",
            "//button[contains(@class, 'close')]",
        ]:
            try:
                btn = driver.find_element(By.XPATH, selector)
                if btn.is_displayed():
                    btn.click()
                    closed = True
                    time.sleep(0.3)
                    break
            except Exception:
                continue

    try:
        driver.execute_script(
            """
            const sels = [
                'iframe[src*="verint"]', 'iframe[src*="foresee"]',
                'iframe[id*="feedback"]', 'iframe[id*="survey"]',
                'iframe[title*="eedback"]', 'iframe[title*="urvey"]',
                'div[id*="feedback"]', 'div[id*="survey"]',
                'div[class*="modal-backdrop"]', 'div[class*="fs-modal"]'
            ];
            sels.forEach(s => document.querySelectorAll(s).forEach(el => el.remove()));
            document.body.style.overflow = 'auto';
            document.body.style.position = 'static';
            """
        )
    except Exception:
        pass

    return closed


def parse_holdings_from_page(driver) -> pd.DataFrame:
    tables = pd.read_html(StringIO(driver.page_source))
    holdings_raw = max(tables, key=len)

    holdings = holdings_raw.iloc[3:].copy()
    holdings.columns = [
        "Issuer",
        "Class",
        "CUSIP",
        "FIGI",
        "Value_USD",
        "Shares",
        "SH_PRN",
        "Put_Call",
        "Discretion",
        "Other_Manager",
        "Voting_Sole",
        "Voting_Shared",
        "Voting_None",
    ]

    for col in ["Value_USD", "Shares"]:
        holdings[col] = (
            holdings[col]
            .astype(str)
            .str.replace(",", "", regex=False)
            .str.strip()
            .replace("", "0")
            .astype(float)
        )

    holdings = holdings.groupby(["Issuer", "CUSIP"], as_index=False).agg(
        {"Value_USD": "sum", "Shares": "sum", "Class": "first"}
    )
    total = holdings["Value_USD"].sum()
    holdings["Weight_%"] = 0 if total == 0 else holdings["Value_USD"] / total * 100
    return holdings.sort_values("Value_USD", ascending=False).reset_index(drop=True)


def _fill_text_box(driver, element, text: str) -> None:
    close_feedback_popup(driver)
    driver.execute_script("arguments[0].value = '';", element)
    driver.execute_script("arguments[0].focus();", element)
    element.click()
    element.clear()
    time.sleep(0.3)
    element.send_keys(text)
    time.sleep(0.5)


def _show_full_search_form(driver) -> None:
    keywords_box = driver.find_element(By.ID, "keywords")
    if keywords_box.is_displayed():
        return

    toggle = driver.find_element(By.ID, "show-full-search-form")
    driver.execute_script("arguments[0].click();", toggle)
    time.sleep(1)
    close_feedback_popup(driver)


def _collect_information_table_links(driver) -> list[dict[str, str]]:
    info_links = driver.find_elements(
        By.XPATH, "//a[contains(text(), '13F-HR') and contains(text(), 'INFORMATION TABLE')]"
    )
    if not info_links:
        info_links = driver.find_elements(By.XPATH, "//a[contains(text(), 'INFORMATION TABLE')]")

    all_urls: list[dict[str, str]] = []
    for link in info_links:
        try:
            row = link.find_element(By.XPATH, "./ancestor::tr")
            filed_date = row.find_element(By.CSS_SELECTOR, "td.filed").text
            try:
                reporting_for = row.find_element(By.CSS_SELECTOR, "td.enddate").text
            except Exception:
                reporting_for = "?"
            all_urls.append(
                {
                    "filed": filed_date,
                    "reporting_for": reporting_for,
                    "url": link.get_attribute("href"),
                }
            )
        except Exception:
            continue

    return sorted(all_urls, key=lambda x: x["reporting_for"], reverse=True)


def _build_comparison(holdings_latest: pd.DataFrame, holdings_prev: pd.DataFrame) -> pd.DataFrame:
    merged = pd.merge(
        holdings_latest[["CUSIP", "Issuer", "Value_USD", "Shares", "Weight_%"]].rename(
            columns={
                "Value_USD": "Value_Latest",
                "Shares": "Shares_Latest",
                "Weight_%": "Weight_Latest",
            }
        ),
        holdings_prev[["CUSIP", "Issuer", "Value_USD", "Shares", "Weight_%"]].rename(
            columns={
                "Value_USD": "Value_Prev",
                "Shares": "Shares_Prev",
                "Weight_%": "Weight_Prev",
            }
        ),
        on="CUSIP",
        how="outer",
        suffixes=("", "_prev"),
    )
    merged["Issuer"] = merged["Issuer"].fillna(merged["Issuer_prev"])
    merged = merged.drop(columns=["Issuer_prev"])

    for col in [
        "Value_Latest",
        "Shares_Latest",
        "Weight_Latest",
        "Value_Prev",
        "Shares_Prev",
        "Weight_Prev",
    ]:
        merged[col] = merged[col].fillna(0)

    merged["Shares_Change"] = merged["Shares_Latest"] - merged["Shares_Prev"]
    merged["Value_Change"] = merged["Value_Latest"] - merged["Value_Prev"]

    def classify(row) -> str:
        if row["Shares_Prev"] == 0 and row["Shares_Latest"] > 0:
            return "NEW"
        if row["Shares_Latest"] == 0 and row["Shares_Prev"] > 0:
            return "CLOSED"
        if row["Shares_Change"] > 0:
            return "ADDED"
        if row["Shares_Change"] < 0:
            return "REDUCED"
        return "UNCHANGED"

    merged["Action"] = merged.apply(classify, axis=1)
    return merged


def analyze_single_fund(driver, wait: WebDriverWait, fund_name: str, config: AppConfig) -> tuple[bool, str]:
    output_folder = config.fund_reports_folder
    fund_safe_name = safe_filename(fund_name)

    print(f"\n{'=' * 70}")
    print(f"  Start analyzing: {fund_name}")
    print(f"{'=' * 70}")

    try:
        driver.get(config.sec_search_url)
        time.sleep(3)
        close_feedback_popup(driver)
        time.sleep(1)
        close_feedback_popup(driver)

        search_box = wait.until(
            EC.element_to_be_clickable((By.XPATH, "//input[contains(@placeholder, 'Search by keyword')]"))
        )
        _fill_text_box(driver, search_box, fund_name)

        if fund_name not in search_box.get_attribute("value"):
            print("  Input failed once, retrying...")
            time.sleep(1)
            _fill_text_box(driver, search_box, fund_name)

        search_box.send_keys(Keys.RETURN)
        time.sleep(4)
        close_feedback_popup(driver)

        _show_full_search_form(driver)
        keywords_box = wait.until(EC.element_to_be_clickable((By.ID, "keywords")))
        _fill_text_box(driver, keywords_box, "13F-HR")

        company_box = wait.until(EC.element_to_be_clickable((By.ID, "entity-full-form")))
        _fill_text_box(driver, company_box, fund_name)
        if fund_name not in company_box.get_attribute("value"):
            print("  Company input failed once, retrying...")
            time.sleep(1)
            _fill_text_box(driver, company_box, fund_name)

        Select(driver.find_element(By.ID, "date-range-select")).select_by_value(config.date_range)
        close_feedback_popup(driver)
        time.sleep(1)

        search_btn = driver.find_element(By.ID, "search")
        driver.execute_script("arguments[0].click();", search_btn)
        time.sleep(4)
        close_feedback_popup(driver)
        print(f"  Search complete: {driver.current_url}")

        all_urls = _collect_information_table_links(driver)
        print(f"  Found {len(all_urls)} information tables:")
        for idx, info in enumerate(all_urls):
            marker = " <- selected" if idx < REPORTS_TO_FETCH else ""
            print(f"    [{idx}] filed={info['filed']} | period={info['reporting_for']}{marker}")

        if len(all_urls) < REPORTS_TO_FETCH:
            return False, f"Only found {len(all_urls)} reports; need at least {REPORTS_TO_FETCH}"

        selected_reports = all_urls[:REPORTS_TO_FETCH]
        holdings_by_period: list[tuple[dict[str, str], pd.DataFrame]] = []

        for idx, report_info in enumerate(selected_reports, 1):
            print(f"  [Period {idx}/{REPORTS_TO_FETCH}] period {report_info['reporting_for']}")
            driver.get(report_info["url"])
            time.sleep(3)
            close_feedback_popup(driver)

            holdings = parse_holdings_from_page(driver)
            holdings["Period"] = report_info["reporting_for"]
            holdings_by_period.append((report_info, holdings))

            aum = holdings["Value_USD"].sum()
            print(f"    Holdings: {len(holdings)}, ${aum / 1e9:.2f}B")

        latest_info, holdings_latest = holdings_by_period[0]
        prev_info, holdings_prev = holdings_by_period[1]

        merged = _build_comparison(holdings_latest, holdings_prev)

        period_latest = latest_info["reporting_for"]
        period_prev = prev_info["reporting_for"]
        top10 = holdings_latest.head(10).copy()
        prev_weight_map = dict(zip(holdings_prev["CUSIP"], holdings_prev["Weight_%"]))
        top10["Weight_Prev_%"] = top10["CUSIP"].map(prev_weight_map).fillna(0)
        top10["Weight_Change"] = top10["Weight_%"] - top10["Weight_Prev_%"]
        top10["Trend"] = top10["Weight_Change"].apply(
            lambda c: "UP" if c > 0.01 else ("DOWN" if c < -0.01 else "-")
        )

        new_pos = merged[merged["Action"] == "NEW"].sort_values("Value_Latest", ascending=False)
        closed_pos = merged[merged["Action"] == "CLOSED"].sort_values("Value_Prev", ascending=False)

        table2_rows = []
        for _, r in new_pos.iterrows():
            table2_rows.append(
                {
                    "Type": "NEW",
                    "Stock": r["Issuer"],
                    "Shares": f"{r['Shares_Latest']:,.0f}",
                    "Value": f"${r['Value_Latest'] / 1e6:,.0f}M",
                    "Weight": f"{r['Weight_Latest']:.2f}%",
                }
            )
        for _, r in closed_pos.iterrows():
            table2_rows.append(
                {
                    "Type": "CLOSED",
                    "Stock": r["Issuer"],
                    "Shares": f"{r['Shares_Prev']:,.0f} -> 0",
                    "Value": f"${r['Value_Prev'] / 1e6:,.0f}M",
                    "Weight": f"{r['Weight_Prev']:.2f}% -> 0%",
                }
            )
        table2 = pd.DataFrame(table2_rows) if table2_rows else pd.DataFrame()

        output_folder.mkdir(parents=True, exist_ok=True)
        output_path = output_folder / f"{fund_safe_name}_Holdings_Report.xlsx"
        with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
            top10.to_excel(writer, sheet_name="Top10", index=False)
            if not table2.empty:
                table2.to_excel(writer, sheet_name="New_Closed", index=False)
            for idx, (report_info, holdings) in enumerate(holdings_by_period):
                if idx == 0:
                    prefix = "Latest"
                elif idx == 1:
                    prefix = "Prev"
                else:
                    prefix = f"Period{idx + 1}"
                holdings.to_excel(
                    writer,
                    sheet_name=f"{prefix}_{report_info['reporting_for']}",
                    index=False,
                )
            merged.sort_values("Value_Latest", ascending=False).to_excel(
                writer, sheet_name="Full_Comparison", index=False
            )

        print(f"  Saved: {output_path}")
        return True, "Success"

    except Exception as exc:
        print(f"  Failed: {exc}")
        return False, str(exc)
