from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "settings.json"
DEFAULT_FUNDS_PATH = PROJECT_ROOT / "config" / "funds.txt"


@dataclass(frozen=True)
class AppConfig:
    fund_reports_folder: Path
    analysis_output_folder: Path
    step_by_step: bool
    browser: str
    wait_seconds: int
    date_range: str
    top_n: int
    chinese_font: str
    sec_search_url: str
    m7_patterns: dict[str, list[str]]


def _resolve_path(value: str, base_dir: Path) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    return base_dir / path


def load_config(config_path: str | Path = DEFAULT_CONFIG_PATH) -> AppConfig:
    config_file = Path(config_path)
    with config_file.open("r", encoding="utf-8") as f:
        raw: dict[str, Any] = json.load(f)

    base_dir = PROJECT_ROOT
    return AppConfig(
        fund_reports_folder=_resolve_path(raw["fund_reports_folder"], base_dir),
        analysis_output_folder=_resolve_path(raw["analysis_output_folder"], base_dir),
        step_by_step=bool(raw.get("step_by_step", True)),
        browser=str(raw.get("browser", "edge")).lower(),
        wait_seconds=int(raw.get("wait_seconds", 15)),
        date_range=str(raw.get("date_range", "1y")),
        top_n=int(raw.get("top_n", 25)),
        chinese_font=str(raw.get("chinese_font", "SimHei")),
        sec_search_url=str(raw.get("sec_search_url", "https://www.sec.gov/edgar/search/")),
        m7_patterns=dict(raw.get("m7_patterns", {})),
    )


def load_funds(funds_path: str | Path = DEFAULT_FUNDS_PATH) -> list[str]:
    funds_file = Path(funds_path)
    funds: list[str] = []
    for line in funds_file.read_text(encoding="utf-8").splitlines():
        name = line.strip()
        if name and not name.startswith("#"):
            funds.append(name)
    return funds
