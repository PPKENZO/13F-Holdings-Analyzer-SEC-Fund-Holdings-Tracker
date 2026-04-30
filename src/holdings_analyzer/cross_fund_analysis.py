from __future__ import annotations

import re
import warnings
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .config import AppConfig

warnings.filterwarnings("ignore")


def setup_font(font_name: str) -> None:
    matplotlib.rcParams["font.sans-serif"] = [font_name, "DejaVu Sans"]
    matplotlib.rcParams["axes.unicode_minus"] = False


def get_fund_name(filename: str) -> str:
    name = filename.replace("_Holdings_Report.xlsx", "").replace("_", " ")
    return re.sub(r"\s+", " ", name).strip()


def match_m7(issuer_name, patterns: dict[str, list[str]]) -> str | None:
    if not isinstance(issuer_name, str):
        return None
    upper = issuer_name.upper().strip()
    for m7_name, needles in patterns.items():
        if any(pattern in upper for pattern in needles):
            return m7_name
    return None


def classify_action(shares_latest: float, shares_prev: float) -> str:
    if shares_prev == 0 and shares_latest > 0:
        return "NEW"
    if shares_latest == 0 and shares_prev > 0:
        return "CLOSED"
    if shares_latest > shares_prev:
        return "ADDED"
    if shares_latest < shares_prev:
        return "REDUCED"
    return "UNCHANGED"


def load_all_funds(data_folder: Path):
    print("\n" + "=" * 70)
    print("  Step 1: Load all fund data")
    print("=" * 70)

    files = [
        f
        for f in data_folder.iterdir()
        if f.name.endswith(".xlsx") and "Holdings_Report" in f.name and not f.name.startswith("_")
    ]

    all_latest = {}
    all_prev = {}
    all_comparison = {}

    for filepath in sorted(files):
        fund_name = get_fund_name(filepath.name)
        try:
            xl = pd.ExcelFile(filepath)
            for sheet_name in xl.sheet_names:
                if sheet_name.startswith("Latest_"):
                    df = pd.read_excel(filepath, sheet_name=sheet_name)
                    if "Weight_%" in df.columns:
                        all_latest[fund_name] = df
                elif sheet_name.startswith("Prev_"):
                    df = pd.read_excel(filepath, sheet_name=sheet_name)
                    if "Weight_%" in df.columns:
                        all_prev[fund_name] = df

                if "Full_Comparison" in sheet_name or "Full" in sheet_name:
                    all_comparison[fund_name] = pd.read_excel(filepath, sheet_name=sheet_name)
        except Exception as exc:
            print(f"  Skipped {filepath.name}: {exc}")

    print(f"  Loaded latest holdings for {len(all_latest)} funds")
    print(f"  Loaded previous holdings for {len(all_prev)} funds")
    print(f"  Loaded comparison data for {len(all_comparison)} funds")
    return all_latest, all_prev, all_comparison


def build_cross_fund_summary(all_latest, all_prev, m7_patterns: dict[str, list[str]]):
    print("\n" + "=" * 70)
    print("  Step 2: Build cross-fund summary")
    print("=" * 70)

    stock_actions = {}
    for fund_name in all_latest:
        latest_df = all_latest[fund_name]
        prev_df = all_prev.get(fund_name, pd.DataFrame())
        if "CUSIP" not in latest_df.columns:
            continue

        latest_map = {
            row["CUSIP"]: {
                "Issuer": row.get("Issuer", ""),
                "Shares": row.get("Shares", 0),
                "Value": row.get("Value_USD", 0),
                "Weight": row.get("Weight_%", 0),
            }
            for _, row in latest_df.iterrows()
        }
        prev_map = {}
        if len(prev_df) > 0 and "CUSIP" in prev_df.columns:
            prev_map = {
                row["CUSIP"]: {
                    "Issuer": row.get("Issuer", ""),
                    "Shares": row.get("Shares", 0),
                    "Value": row.get("Value_USD", 0),
                    "Weight": row.get("Weight_%", 0),
                }
                for _, row in prev_df.iterrows()
            }

        for cusip in set(latest_map.keys()) | set(prev_map.keys()):
            latest = latest_map.get(cusip, {"Issuer": "", "Shares": 0, "Value": 0, "Weight": 0})
            prev = prev_map.get(cusip, {"Issuer": "", "Shares": 0, "Value": 0, "Weight": 0})
            issuer = latest["Issuer"] if latest["Issuer"] else prev["Issuer"]
            action = classify_action(latest["Shares"], prev["Shares"])

            if cusip not in stock_actions:
                stock_actions[cusip] = {
                    "Issuer": issuer,
                    "CUSIP": cusip,
                    "NEW_funds": [],
                    "CLOSED_funds": [],
                    "ADDED_funds": [],
                    "REDUCED_funds": [],
                    "UNCHANGED_funds": [],
                    "total_value_latest": 0,
                    "total_shares_change": 0,
                    "total_value_change": 0,
                    "weight_changes": [],
                }

            stock_actions[cusip][f"{action}_funds"].append(fund_name)
            stock_actions[cusip]["total_value_latest"] += latest["Value"]
            stock_actions[cusip]["total_shares_change"] += latest["Shares"] - prev["Shares"]
            stock_actions[cusip]["total_value_change"] += latest["Value"] - prev["Value"]
            stock_actions[cusip]["weight_changes"].append(latest["Weight"] - prev["Weight"])

    records = []
    for cusip, info in stock_actions.items():
        n_new = len(info["NEW_funds"])
        n_closed = len(info["CLOSED_funds"])
        n_added = len(info["ADDED_funds"])
        n_reduced = len(info["REDUCED_funds"])
        records.append(
            {
                "CUSIP": cusip,
                "Issuer": info["Issuer"],
                "M7": match_m7(info["Issuer"], m7_patterns),
                "N_New": n_new,
                "N_Closed": n_closed,
                "N_Added": n_added,
                "N_Reduced": n_reduced,
                "N_Unchanged": len(info["UNCHANGED_funds"]),
                "N_Bull": n_new + n_added,
                "N_Bear": n_closed + n_reduced,
                "N_Total_Active": n_new + n_closed + n_added + n_reduced,
                "Net_Direction": (n_new + n_added) - (n_closed + n_reduced),
                "Total_Value_Latest": info["total_value_latest"],
                "Total_Shares_Change": info["total_shares_change"],
                "Total_Value_Change": info["total_value_change"],
                "Avg_Weight_Change": np.mean(info["weight_changes"]) if info["weight_changes"] else 0,
                "New_Funds": ", ".join(info["NEW_funds"][:10]),
                "Closed_Funds": ", ".join(info["CLOSED_funds"][:10]),
                "Added_Funds": ", ".join(info["ADDED_funds"][:10]),
                "Reduced_Funds": ", ".join(info["REDUCED_funds"][:10]),
            }
        )

    df_summary = pd.DataFrame(records).sort_values("N_Total_Active", ascending=False)
    print(f"  Stocks with activity: {len(df_summary)}")
    print(f"  M7 records: {df_summary['M7'].notna().sum() if not df_summary.empty else 0}")
    return df_summary, stock_actions


def _barh_top(df, value_col, label_col, path, title, xlabel, color_fn, detail_fn=None):
    fig, ax = plt.subplots(figsize=(14, 10))
    y = range(len(df))
    labels = [str(s)[:28] for s in df[label_col].values]
    colors = [color_fn(row) for _, row in df.iterrows()]
    ax.barh(y, df[value_col].values, color=colors, edgecolor="white", height=0.7, alpha=0.85)
    if detail_fn:
        for i, (_, row) in enumerate(df.iterrows()):
            ax.text(row[value_col] + 0.2, i, detail_fn(row), va="center", fontsize=7, color="#555")
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=9)
    ax.set_xlabel(xlabel, fontsize=11)
    ax.set_title(title, fontsize=14, fontweight="bold")
    ax.invert_yaxis()
    ax.grid(True, alpha=0.2, axis="x")
    plt.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close()


def plot_top_changes(df_summary: pd.DataFrame, output_folder: Path, top_n: int) -> None:
    print("\n" + "=" * 70)
    print("  Step 3: Top changes")
    print("=" * 70)

    _barh_top(
        df_summary.sort_values("N_Bull", ascending=False).head(top_n),
        "N_Bull",
        "Issuer",
        output_folder / "01_most_bought.png",
        f"Top {top_n} Most Bought Stocks by Institutional Funds\n(Red = M7 stock)",
        "Number of Funds Buying (Added + New)",
        lambda row: "#e74c3c" if row["M7"] else "#3498db",
        lambda row: f"  +{row['N_Added']} added, +{row['N_New']} new",
    )
    print("  Saved chart 01")

    _barh_top(
        df_summary.sort_values("N_Bear", ascending=False).head(top_n),
        "N_Bear",
        "Issuer",
        output_folder / "02_most_sold.png",
        f"Top {top_n} Most Sold Stocks by Institutional Funds\n(Red = M7 stock)",
        "Number of Funds Selling (Reduced + Closed)",
        lambda row: "#e74c3c" if row["M7"] else "#e67e22",
        lambda row: f"  -{row['N_Reduced']} reduced, -{row['N_Closed']} closed",
    )
    print("  Saved chart 02")

    _barh_top(
        df_summary[df_summary["N_New"] > 0].sort_values("N_New", ascending=False).head(top_n),
        "N_New",
        "Issuer",
        output_folder / "03_most_new_positions.png",
        f"Top {top_n} Stocks with Most New Positions\n(Red = M7)",
        "Number of Funds Opening New Position",
        lambda row: "#e74c3c" if row["M7"] else "#27ae60",
    )
    print("  Saved chart 03")

    _barh_top(
        df_summary[df_summary["N_Closed"] > 0].sort_values("N_Closed", ascending=False).head(top_n),
        "N_Closed",
        "Issuer",
        output_folder / "04_most_exits.png",
        f"Top {top_n} Stocks with Most Full Exits\n(Red = M7)",
        "Number of Funds Fully Exiting",
        lambda row: "#e74c3c" if row["M7"] else "#8e44ad",
    )
    print("  Saved chart 04")

    df_net = df_summary[df_summary["N_Total_Active"] >= 3].copy()
    df_net_top = pd.concat([df_net.nlargest(15, "Net_Direction"), df_net.nsmallest(15, "Net_Direction")])
    df_net_top = df_net_top.drop_duplicates().sort_values("Net_Direction")
    _barh_top(
        df_net_top,
        "Net_Direction",
        "Issuer",
        output_folder / "05_net_direction.png",
        "Net Institutional Sentiment\n(Green = more buyers than sellers, Red = more sellers)",
        "Net Direction (Buyers - Sellers)",
        lambda row: "#27ae60" if row["Net_Direction"] > 0 else "#e74c3c",
    )
    print("  Saved chart 05")


def plot_m7_analysis(df_summary: pd.DataFrame, output_folder: Path) -> dict[str, dict]:
    print("\n" + "=" * 70)
    print("  Step 4: M7 analysis")
    print("=" * 70)

    m7_names = ["Apple", "Microsoft", "Alphabet", "Amazon", "Meta", "Nvidia", "Tesla"]
    m7_data: dict[str, dict] = {}
    for m7_name in m7_names:
        rows = df_summary[df_summary["M7"] == m7_name]
        if len(rows) == 0:
            m7_data[m7_name] = {
                "N_Added": 0,
                "N_Reduced": 0,
                "N_New": 0,
                "N_Closed": 0,
                "N_Unchanged": 0,
                "Added_Funds": "",
                "Reduced_Funds": "",
                "New_Funds": "",
                "Closed_Funds": "",
            }
            continue

        m7_data[m7_name] = {
            "N_Added": rows["N_Added"].sum(),
            "N_Reduced": rows["N_Reduced"].sum(),
            "N_New": rows["N_New"].sum(),
            "N_Closed": rows["N_Closed"].sum(),
            "N_Unchanged": rows["N_Unchanged"].sum(),
            "Added_Funds": ", ".join(rows["Added_Funds"].dropna().tolist()),
            "Reduced_Funds": ", ".join(rows["Reduced_Funds"].dropna().tolist()),
            "New_Funds": ", ".join(rows["New_Funds"].dropna().tolist()),
            "Closed_Funds": ", ".join(rows["Closed_Funds"].dropna().tolist()),
        }

    fig, ax = plt.subplots(figsize=(16, 9))
    x = np.arange(len(m7_names))
    width = 0.2
    series = [
        ("Added", [m7_data[n]["N_Added"] for n in m7_names], "#27ae60", -1.5),
        ("New Position", [m7_data[n]["N_New"] for n in m7_names], "#2ecc71", -0.5),
        ("Reduced", [m7_data[n]["N_Reduced"] for n in m7_names], "#e67e22", 0.5),
        ("Closed", [m7_data[n]["N_Closed"] for n in m7_names], "#e74c3c", 1.5),
    ]
    for label, values, color, offset in series:
        bars = ax.bar(x + offset * width, values, width, label=label, color=color, alpha=0.85)
        for bar in bars:
            h = bar.get_height()
            if h > 0:
                ax.text(bar.get_x() + bar.get_width() / 2, h + 0.2, str(int(h)), ha="center", fontsize=9)

    ax.set_xticks(x)
    ax.set_xticklabels(m7_names, fontsize=12, fontweight="bold")
    ax.set_ylabel("Number of Funds", fontsize=11)
    ax.set_title("Magnificent 7: Institutional Fund Actions Summary", fontsize=14, fontweight="bold")
    ax.legend(fontsize=11, loc="upper right")
    ax.grid(True, alpha=0.2, axis="y")
    plt.tight_layout()
    fig.savefig(output_folder / "06_m7_summary.png", dpi=150, bbox_inches="tight")
    plt.close()
    print("  Saved chart 06")

    fig, axes = plt.subplots(4, 2, figsize=(22, 28))
    axes = axes.flatten()
    for idx, m7_name in enumerate(m7_names):
        ax = axes[idx]
        data = m7_data[m7_name]
        categories = ["Added", "New Position", "Reduced", "Closed"]
        values = [data["N_Added"], data["N_New"], data["N_Reduced"], data["N_Closed"]]
        ax.barh(categories, values, color=["#27ae60", "#2ecc71", "#e67e22", "#e74c3c"], height=0.6)

        text_y = 0.95
        for cat, key in [
            ("Added", "Added_Funds"),
            ("New Position", "New_Funds"),
            ("Reduced", "Reduced_Funds"),
            ("Closed", "Closed_Funds"),
        ]:
            funds_str = data[key]
            if funds_str:
                fund_names = [f.strip() for f in funds_str.split(",") if f.strip()][:8]
                text = f"{cat}: {', '.join(fund_names)}"
                ax.text(0.02, text_y, text[:80], transform=ax.transAxes, fontsize=6, alpha=0.7, va="top")
                text_y -= 0.06

        ax.set_title(m7_name, fontsize=14, fontweight="bold")
        ax.set_xlim(0, max(max(values) * 1.3, 5))
        ax.grid(True, alpha=0.2, axis="x")

    axes[7].axis("off")
    total_bull = sum(m7_data[n]["N_Added"] + m7_data[n]["N_New"] for n in m7_names)
    total_bear = sum(m7_data[n]["N_Reduced"] + m7_data[n]["N_Closed"] for n in m7_names)
    summary_text = (
        "M7 Overall Summary\n"
        "------------------------------\n"
        f"Total Buying Actions:  {total_bull}\n"
        f"Total Selling Actions: {total_bear}\n"
        f"Net Sentiment: {'BULLISH' if total_bull > total_bear else 'BEARISH'}\n"
        f"Bull/Bear Ratio: {total_bull / total_bear:.2f}" if total_bear > 0 else ""
    )
    axes[7].text(0.5, 0.5, summary_text, transform=axes[7].transAxes, fontsize=14, ha="center", va="center")
    plt.suptitle("Magnificent 7: Detailed Fund Actions per Stock", fontsize=16, fontweight="bold", y=1.01)
    plt.tight_layout()
    fig.savefig(output_folder / "07_m7_detail.png", dpi=150, bbox_inches="tight")
    plt.close()
    print("  Saved chart 07")

    return m7_data


def plot_concentration_analysis(df_summary: pd.DataFrame, output_folder: Path) -> None:
    print("\n" + "=" * 70)
    print("  Step 5: Concentration analysis")
    print("=" * 70)

    df_active = df_summary[df_summary["N_Total_Active"] > 0].copy().sort_values("N_Total_Active", ascending=False)
    total_actions = df_active["N_Total_Active"].sum()
    df_active["CumPct"] = df_active["N_Total_Active"].cumsum() / total_actions * 100
    df_active["Rank"] = range(1, len(df_active) + 1)

    fig, ax1 = plt.subplots(figsize=(16, 8))
    top50 = df_active.head(50)
    x = range(len(top50))
    labels = [str(s)[:20] for s in top50["Issuer"].values]
    colors = ["#e74c3c" if m else "#3498db" for m in top50["M7"].values]
    ax1.bar(x, top50["N_Total_Active"].values, color=colors, alpha=0.75, edgecolor="white")
    ax1.set_ylabel("Number of Fund Actions", fontsize=11, color="#3498db")
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, rotation=75, ha="right", fontsize=7)

    ax2 = ax1.twinx()
    ax2.plot(x, top50["CumPct"].values, color="#e74c3c", linewidth=2.5, marker="o", markersize=3)
    ax2.set_ylabel("Cumulative % of All Actions", fontsize=11, color="#e74c3c")
    ax2.set_ylim(0, 105)
    ax1.set_title("Pareto Analysis: Are Position Changes Concentrated?\n(Red bars = M7 stocks)", fontsize=14)
    ax1.grid(True, alpha=0.15, axis="y")
    plt.tight_layout()
    fig.savefig(output_folder / "08_pareto_concentration.png", dpi=150, bbox_inches="tight")
    plt.close()

    print(f"  Top 10 stocks: {df_active.head(10)['CumPct'].max():.1f}% of all actions")
    print(f"  Top 20 stocks: {df_active.head(20)['CumPct'].max():.1f}% of all actions")
    print(f"  Top 50 stocks: {df_active.head(50)['CumPct'].max():.1f}% of all actions")
    print("  Saved chart 08")


def plot_consensus_analysis(df_summary: pd.DataFrame, output_folder: Path) -> None:
    print("\n" + "=" * 70)
    print("  Step 6: Consensus analysis")
    print("=" * 70)

    df_active = df_summary[df_summary["N_Total_Active"] >= 3].copy()
    df_active["Consensus_Score"] = df_active["N_Bull"] - df_active["N_Bear"]

    fig, ax = plt.subplots(figsize=(16, 12))
    sizes = np.clip(df_active["N_Total_Active"].values * 15, 30, 500)
    scatter = ax.scatter(
        df_active["N_Bull"],
        df_active["N_Bear"],
        s=sizes,
        c=df_active["Consensus_Score"],
        cmap="RdYlGn",
        edgecolors="white",
        linewidth=0.5,
        alpha=0.75,
        vmin=-10,
        vmax=10,
    )
    plt.colorbar(scatter, ax=ax, label="Net Direction (Bull - Bear)", shrink=0.8)
    for _, row in df_active.head(40).iterrows():
        if row["N_Bull"] >= 5 or row["N_Bear"] >= 5 or abs(row["Consensus_Score"]) >= 5:
            ax.annotate(str(row["Issuer"])[:18], (row["N_Bull"], row["N_Bear"]), fontsize=6, xytext=(4, 4), textcoords="offset points")
    max_val = max(df_active["N_Bull"].max(), df_active["N_Bear"].max())
    ax.plot([0, max_val], [0, max_val], "k--", alpha=0.3, label="Neutral line")
    ax.set_xlabel("Number of Funds Buying (Added + New)", fontsize=12)
    ax.set_ylabel("Number of Funds Selling (Reduced + Closed)", fontsize=12)
    ax.set_title("Institutional Consensus Map", fontsize=14, fontweight="bold")
    ax.legend(fontsize=9, loc="upper left")
    ax.grid(True, alpha=0.15)
    plt.tight_layout()
    fig.savefig(output_folder / "09_consensus_map.png", dpi=150, bbox_inches="tight")
    plt.close()
    print("  Saved chart 09")

    top_loved = df_active.nlargest(15, "Consensus_Score")
    top_hated = df_active.nsmallest(15, "Consensus_Score")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(22, 10))
    for ax, frame, title, color in [
        (ax1, top_loved, "Most Loved by Consensus", "#27ae60"),
        (ax2, top_hated, "Most Abandoned by Consensus", "#e74c3c"),
    ]:
        y = range(len(frame))
        labels = [str(s)[:26] for s in frame["Issuer"].values]
        ax.barh(y, frame["Consensus_Score"].values, color=color, edgecolor="white", height=0.7, alpha=0.85)
        ax.set_yticks(y)
        ax.set_yticklabels(labels, fontsize=9)
        ax.set_xlabel("Net Direction (Bull - Bear)", fontsize=11)
        ax.set_title(title, fontsize=13, fontweight="bold", color=color)
        ax.invert_yaxis()
        ax.grid(True, alpha=0.2, axis="x")
    plt.tight_layout()
    fig.savefig(output_folder / "10_loved_vs_hated.png", dpi=150, bbox_inches="tight")
    plt.close()
    print("  Saved chart 10")


def plot_additional_insights(df_summary: pd.DataFrame, output_folder: Path) -> None:
    print("\n" + "=" * 70)
    print("  Step 7: Additional insights")
    print("=" * 70)

    df_active = df_summary[df_summary["N_Total_Active"] >= 4].copy()
    df_active["Controversy"] = df_active[["N_Bull", "N_Bear"]].min(axis=1)
    df_controversial = df_active.nlargest(20, "Controversy")

    fig, ax = plt.subplots(figsize=(16, 10))
    y = np.arange(len(df_controversial))
    height = 0.35
    ax.barh(y - height / 2, df_controversial["N_Bull"].values, height=height, color="#27ae60", label="Buying", alpha=0.85)
    ax.barh(y + height / 2, -df_controversial["N_Bear"].values, height=height, color="#e74c3c", label="Selling", alpha=0.85)
    ax.set_yticks(y)
    ax.set_yticklabels([str(s)[:26] for s in df_controversial["Issuer"].values], fontsize=9)
    ax.set_xlabel("Number of Funds", fontsize=11)
    ax.set_title("Most Controversial Stocks", fontsize=14, fontweight="bold")
    ax.axvline(x=0, color="black", linewidth=0.8)
    ax.legend(fontsize=11)
    ax.grid(True, alpha=0.2, axis="x")
    plt.tight_layout()
    fig.savefig(output_folder / "11_most_controversial.png", dpi=150, bbox_inches="tight")
    plt.close()
    print("  Saved chart 11")

    m7_rows = df_summary[df_summary["M7"].notna()]
    non_m7 = df_summary[df_summary["M7"].isna()]
    categories = ["M7 Stocks", "Top 50 Non-M7"]
    bull_vals = [m7_rows["N_Bull"].sum(), non_m7.nlargest(50, "N_Total_Active")["N_Bull"].sum()]
    bear_vals = [m7_rows["N_Bear"].sum(), non_m7.nlargest(50, "N_Total_Active")["N_Bear"].sum()]
    fig, ax = plt.subplots(figsize=(10, 7))
    x = np.arange(len(categories))
    width = 0.35
    ax.bar(x - width / 2, bull_vals, width, label="Buying", color="#27ae60", alpha=0.85)
    ax.bar(x + width / 2, bear_vals, width, label="Selling", color="#e74c3c", alpha=0.85)
    ax.set_xticks(x)
    ax.set_xticklabels(categories, fontsize=12)
    ax.set_ylabel("Total Fund Actions", fontsize=11)
    ax.set_title("M7 vs Non-M7: Where is the Money Flowing?", fontsize=14, fontweight="bold")
    ax.legend(fontsize=11)
    ax.grid(True, alpha=0.2, axis="y")
    plt.tight_layout()
    fig.savefig(output_folder / "12_m7_vs_non_m7.png", dpi=150, bbox_inches="tight")
    plt.close()
    print("  Saved chart 12")

    lonely_new = df_summary[(df_summary["N_New"] == 1) & (df_summary["N_Total_Active"] == 1)]
    lonely_new = lonely_new.sort_values("Total_Value_Latest", ascending=False).head(20)
    if len(lonely_new) > 0:
        fig, ax = plt.subplots(figsize=(14, 10))
        y = range(len(lonely_new))
        labels = [f"{str(s)[:22]} <- {str(f)[:20]}" for s, f in zip(lonely_new["Issuer"].values, lonely_new["New_Funds"].values)]
        ax.barh(y, lonely_new["Total_Value_Latest"].values / 1e6, color="#9b59b6", edgecolor="white", height=0.7)
        ax.set_yticks(y)
        ax.set_yticklabels(labels, fontsize=8)
        ax.set_xlabel("Position Value ($M)", fontsize=11)
        ax.set_title("Lone Picks: New Positions Held by Only 1 Fund", fontsize=14, fontweight="bold")
        ax.invert_yaxis()
        ax.grid(True, alpha=0.2, axis="x")
        plt.tight_layout()
        fig.savefig(output_folder / "13_lone_picks.png", dpi=150, bbox_inches="tight")
        plt.close()
        print("  Saved chart 13")


def save_excel_report(df_summary: pd.DataFrame, m7_data: dict[str, dict], output_folder: Path) -> None:
    print("\n" + "=" * 70)
    print("  Save Excel report")
    print("=" * 70)

    output_path = output_folder / "Institutional_Holdings_Change_Report.xlsx"
    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        df_summary.sort_values("N_Total_Active", ascending=False).to_excel(writer, sheet_name="Full_Summary", index=False)
        df_summary.nlargest(50, "N_Bull").to_excel(writer, sheet_name="Most_Bought", index=False)
        df_summary.nlargest(50, "N_Bear").to_excel(writer, sheet_name="Most_Sold", index=False)
        df_summary[df_summary["N_New"] > 0].sort_values("N_New", ascending=False).to_excel(writer, sheet_name="New_Positions", index=False)
        df_summary[df_summary["N_Closed"] > 0].sort_values("N_Closed", ascending=False).to_excel(writer, sheet_name="Closed_Positions", index=False)
        pd.DataFrame(
            [
                {
                    "Stock": name,
                    "Added": data["N_Added"],
                    "New": data["N_New"],
                    "Reduced": data["N_Reduced"],
                    "Closed": data["N_Closed"],
                    "Net": (data["N_Added"] + data["N_New"]) - (data["N_Reduced"] + data["N_Closed"]),
                    "Added_Funds": data["Added_Funds"],
                    "Reduced_Funds": data["Reduced_Funds"],
                    "New_Funds": data["New_Funds"],
                    "Closed_Funds": data["Closed_Funds"],
                }
                for name, data in m7_data.items()
            ]
        ).to_excel(writer, sheet_name="M7_Detail", index=False)

        df_active = df_summary[df_summary["N_Total_Active"] >= 3].copy()
        df_active["Controversy"] = df_active[["N_Bull", "N_Bear"]].min(axis=1)
        df_active.nlargest(50, "Controversy").to_excel(writer, sheet_name="Most_Controversial", index=False)

    print(f"  Report saved: {output_path}")


def run_summary(config: AppConfig) -> None:
    print("\n" + "=" * 70)
    print("  Institutional Holdings Change Analysis")
    print("=" * 70)

    setup_font(config.chinese_font)
    config.analysis_output_folder.mkdir(parents=True, exist_ok=True)
    all_latest, all_prev, _ = load_all_funds(config.fund_reports_folder)
    if len(all_latest) == 0:
        print(f"  No fund data found. Check: {config.fund_reports_folder}")
        return

    df_summary, _ = build_cross_fund_summary(all_latest, all_prev, config.m7_patterns)
    plot_top_changes(df_summary, config.analysis_output_folder, config.top_n)
    m7_data = plot_m7_analysis(df_summary, config.analysis_output_folder)
    plot_concentration_analysis(df_summary, config.analysis_output_folder)
    plot_consensus_analysis(df_summary, config.analysis_output_folder)
    plot_additional_insights(df_summary, config.analysis_output_folder)
    save_excel_report(df_summary, m7_data, config.analysis_output_folder)

    print("\n" + "=" * 70)
    print("  All done")
    print(f"  Output: {config.analysis_output_folder}")
    print("  Charts: 13")
    print("  Excel: Institutional_Holdings_Change_Report.xlsx")
    print("=" * 70)
