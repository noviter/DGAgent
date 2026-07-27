from __future__ import annotations

import csv
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Iterable, Sequence


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
PROCESSED_DIR = DATA_DIR / "processed"
STANDARD_DIR = DATA_DIR / "standard"
GRAPH_DIR = DATA_DIR / "graph"
VECTOR_DIR = DATA_DIR / "vector"

GENERATED_PARTS = {"processed", "standard", "graph", "vector", "raw"}
SOURCE_SUFFIXES = {".xlsx", ".xls", ".docx", ".doc", ".pdf", ".drawio", ".zip"}


def ensure_dirs() -> None:
    for path in (PROCESSED_DIR, STANDARD_DIR, GRAPH_DIR, VECTOR_DIR):
        path.mkdir(parents=True, exist_ok=True)


def stable_id(prefix: str, *parts: object, length: int = 10) -> str:
    joined = "|".join("" if p is None else str(p) for p in parts)
    digest = hashlib.sha1(joined.encode("utf-8", errors="ignore")).hexdigest()[:length].upper()
    return f"{prefix}{digest}"


def clean_text(value: object) -> str:
    if value is None:
        return ""
    text = str(value)
    if text.lower() == "nan":
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t\u3000]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def normalize_name(value: object) -> str:
    text = clean_text(value)
    text = re.sub(r"^[（(][^）)]{1,8}[）)]", "", text)
    text = text.replace(" ", "")
    return text.strip("；;，,。")


def sanitize_sensitive(text: str) -> str:
    text = re.sub(r"(?i)(api[_-]?key|token|secret|password|pwd|密钥|密码)\s*[:=：]\s*\S+", r"\1: [已脱敏]", text)
    text = re.sub(r"(?<!\d)1[3-9]\d{9}(?!\d)", "1**********", text)
    text = re.sub(r"(?<!\d)\d{17}[\dXx](?!\d)", "******************", text)
    text = re.sub(r"(?<!\d)(?:\d{1,3}\.){3}\d{1,3}(?!\d)", "***.***.***.***", text)
    return text


def split_list(value: object) -> list[str]:
    text = clean_text(value)
    if not text:
        return []
    parts = re.split(r"[\n；;、，,]+", text)
    return [p.strip() for p in parts if p.strip()]


def split_process_steps(text: object) -> list[str]:
    value = clean_text(text)
    if not value or value.startswith("缺失"):
        return []
    value = value.replace("；\n", "；").replace("\n；", "；")
    if "\n" in value:
        parts = re.split(r"\n+", value)
    else:
        parts = re.split(r"(?<=；)|(?<=。)", value)
    cleaned = []
    for part in parts:
        part = clean_text(part).strip("；;。 ")
        if len(part) >= 4:
            cleaned.append(part)
    if len(cleaned) <= 1 and "；" in value:
        cleaned = [clean_text(p).strip("；;。 ") for p in value.split("；") if len(clean_text(p)) >= 4]
    return cleaned


def classify_domain(text: object) -> str:
    value = clean_text(text)
    rules = [
        ("农村公路", "农村公路"),
        ("养护", "公路养护"),
        ("财务|资金|审计|资产", "财务资产"),
        ("建设|工程|国省干线|项目", "工程建设"),
        ("规划|计划|统计", "规划统计"),
        ("公路管理|普通公路", "公路管理"),
    ]
    for pattern, domain in rules:
        if re.search(pattern, value):
            return domain
    return "综合管理"


def classify_matter_type(text: object) -> str:
    value = clean_text(text)
    rules = [
        ("审批|审核|审查|许可|验收|备案|核备", "审批备案"),
        ("监督|监管|督导|检查|考核|评价", "监管考核"),
        ("养护|巡查|路况|病害", "养护"),
        ("建设|工程|施工|招投标|项目", "建设"),
        ("资金|财务|审计|资产|拨付|绩效", "资金资产"),
        ("规划|计划|统计|年度", "规划统计"),
    ]
    for pattern, matter_type in rules:
        if re.search(pattern, value):
            return matter_type
    return "综合管理"


def sensitivity_level(*values: object) -> str:
    text = " ".join(clean_text(v) for v in values)
    if re.search(r"密码|密钥|账号|身份证|手机号|电话|token|secret|password|pwd|连接串|IP", text, re.I):
        return "敏感"
    if re.search(r"不予开放|涉密|3级|4级|内部", text):
        return "内部"
    return "一般"


def write_csv(path: Path, rows: Sequence[dict], fieldnames: Sequence[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fieldnames is None:
        keys: list[str] = []
        for row in rows:
            for key in row.keys():
                if key not in keys:
                    keys.append(key)
        fieldnames = keys
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(fieldnames), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def write_jsonl(path: Path, rows: Iterable[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def iter_source_files() -> list[Path]:
    files: list[Path] = []
    for path in DATA_DIR.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(DATA_DIR)
        if rel.parts and rel.parts[0] in GENERATED_PARTS:
            continue
        if path.name.startswith("~$"):
            continue
        # Runtime databases, logs, and generated artifacts can live below data/
        # but must never inflate source-material statistics or evidence indexes.
        if path.suffix.lower() not in SOURCE_SUFFIXES:
            continue
        files.append(path)
    return sorted(files, key=lambda p: str(p).lower())


def env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default
