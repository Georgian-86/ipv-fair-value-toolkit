"""Configuration loading: methodology (ipv.yml) and checks (checks.yml)."""
import os
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def db_path() -> Path:
    return Path(os.environ.get("IPV_DB_PATH", ROOT / "data" / "ipv.db"))


def output_dir() -> Path:
    return Path(os.environ.get("IPV_OUTPUT_DIR", ROOT / "out"))


@lru_cache(maxsize=1)
def ipv_config() -> dict:
    path = Path(os.environ.get("IPV_CONFIG", ROOT / "config" / "ipv.yml"))
    with open(path, "r") as fh:
        return yaml.safe_load(fh)


@lru_cache(maxsize=1)
def checks_config() -> dict:
    path = Path(os.environ.get("IPV_CHECKS_CONFIG", ROOT / "config" / "checks.yml"))
    with open(path, "r") as fh:
        return yaml.safe_load(fh)


def severity_band(score: float, cfg: dict) -> str:
    bands = cfg["severity_bands"]
    if score >= bands["high"]:
        return "HIGH"
    if score >= bands["medium"]:
        return "MEDIUM"
    return "LOW"
