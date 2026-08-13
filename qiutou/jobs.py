from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

HEADER_MAP = {
    "公司名称": "company",
    "招聘岗位": "title",
    "投递链接": "apply_url",
    "公告链接": "notice_url",
    "工作地点": "cities",
    "行业分类": "industry",
    "企业性质": "nature",
    "学历要求": "education",
    "专业要求": "major",
    "截止时间": "deadline",
    "批次": "batch",
    "届次": "cohort",
    "是否笔试": "exam",
    "备注": "note",
    "公告来源": "source",
    "更新时间": "updated_at",
}

CITY_SPLIT = re.compile(r"[,，/、;；|]+")
PLUS_CITIES = re.compile(r"\s*\+\d+\s*$")
DEADLINE_RE = re.compile(r"(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})")
INSTRUCTION_MARKERS = ("使用说明", "筛选前", "表格说明")


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        parts = []
        for item in value:
            if isinstance(item, dict):
                parts.append(str(item.get("text") or item.get("name") or item.get("link") or ""))
            else:
                parts.append(str(item))
        return ",".join(p for p in parts if p)
    if isinstance(value, dict):
        return str(value.get("text") or value.get("name") or value.get("link") or "")
    return str(value).strip()


def split_cities(raw: str) -> List[str]:
    text = PLUS_CITIES.sub("", (raw or "").strip())
    if not text:
        return []
    parts = [PLUS_CITIES.sub("", p).strip() for p in CITY_SPLIT.split(text)]
    return [p for p in parts if p]


def fingerprint(company: str, title: str, apply_url: str) -> str:
    raw = "|".join([company.strip(), title.strip(), apply_url.strip()])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def _decode_bytes(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _normalize_header(name: str) -> str:
    return re.sub(r"\s+", "", (name or "").strip())


def is_instruction_row(company: str) -> bool:
    name = company or ""
    return any(marker in name for marker in INSTRUCTION_MARKERS)


def deadline_passed(text: str) -> bool:
    raw = (text or "").strip()
    if not raw or "尽快" in raw:
        return False
    match = DEADLINE_RE.search(raw)
    if not match:
        return False
    from datetime import date

    try:
        due = date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return False
    return due < date.today()


def map_row(raw: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    mapped: Dict[str, str] = {}
    for key, value in raw.items():
        field = HEADER_MAP.get(_normalize_header(str(key)))
        if field:
            mapped[field] = _cell(value)
    company = mapped.get("company", "").strip()
    if not company or is_instruction_row(company):
        return None
    title = mapped.get("title", "").strip()
    apply_url = mapped.get("apply_url", "").strip()
    cities = split_cities(mapped.get("cities", ""))
    return {
        "fingerprint": fingerprint(company, title, apply_url),
        "company": company,
        "title": title,
        "apply_url": apply_url,
        "notice_url": mapped.get("notice_url", "").strip(),
        "cities": cities,
        "industry": mapped.get("industry", "").strip(),
        "nature": mapped.get("nature", "").strip(),
        "education": mapped.get("education", "").strip(),
        "major": mapped.get("major", "").strip(),
        "deadline": mapped.get("deadline", "").strip(),
        "batch": mapped.get("batch", "").strip(),
        "cohort": mapped.get("cohort", "").strip(),
        "exam": mapped.get("exam", "").strip(),
        "note": mapped.get("note", "").strip(),
        "source": mapped.get("source", "").strip(),
        "updated_at": mapped.get("updated_at", "").strip(),
    }


def parse_csv_text(text: str) -> List[Dict[str, Any]]:
    reader = csv.DictReader(io.StringIO(text))
    rows = []
    for raw in reader:
        item = map_row(raw)
        if item:
            rows.append(item)
    return rows


def parse_xlsx(path: Path) -> List[Dict[str, Any]]:
    from openpyxl import load_workbook

    wb = load_workbook(path, read_only=True, data_only=True)
    sheet = None
    for name in wb.sheetnames:
        if "校招" in name or "汇总" in name:
            sheet = wb[name]
            break
    sheet = sheet or wb[wb.sheetnames[0]]
    rows_iter = sheet.iter_rows(values_only=True)
    headers = [_normalize_header(str(h or "")) for h in next(rows_iter)]
    out = []
    for values in rows_iter:
        raw = {headers[i]: values[i] if i < len(values) else "" for i in range(len(headers))}
        item = map_row(raw)
        if item:
            out.append(item)
    return out


def parse_upload(filename: str, data: bytes) -> List[Dict[str, Any]]:
    suffix = Path(filename).suffix.lower()
    if suffix in {".xlsx", ".xlsm"}:
        tmp = Path(filename)
        from tempfile import NamedTemporaryFile

        with NamedTemporaryFile(suffix=suffix, delete=False) as fh:
            fh.write(data)
            tmp_path = Path(fh.name)
        try:
            return parse_xlsx(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)
    if suffix in {".csv", ".txt"}:
        return parse_csv_text(_decode_bytes(data))
    raise ValueError("请使用 CSV 或 Excel（.xlsx）")


SEED_FIELDS = (
    "fingerprint",
    "company",
    "title",
    "apply_url",
    "notice_url",
    "cities",
    "industry",
    "nature",
    "education",
    "major",
    "deadline",
    "batch",
    "cohort",
    "exam",
    "note",
    "updated_at",
)
_PROMO_RE = re.compile(
    r"(?:[,，、;；|/]\s*)?(?:小红书[-—–]?)?婉清学姐(?:冲冲冲的店(?:唯一)?正版|整理)?"
)


def strip_promo(text: str) -> str:
    if not text:
        return ""
    cleaned = _PROMO_RE.sub("", str(text))
    cleaned = re.sub(r"[,，、;；|/]\s*$", "", cleaned)
    cleaned = re.sub(r"^\s*[,，、;；|/]+", "", cleaned)
    return cleaned.strip()


def public_note(note: str) -> str:
    text = strip_promo(note)
    if text in {"", "/", "-", "无", "无。"}:
        return ""
    if "小红书" in text and ("正版" in text or "的店" in text):
        return ""
    return text


def job_to_seed_item(row: Dict[str, Any]) -> Dict[str, Any]:
    cities = row.get("cities") or []
    if isinstance(cities, str):
        cities = json.loads(cities) if cities.lstrip().startswith("[") else split_cities(cities)
    item = {key: row.get(key, "" if key != "cities" else []) for key in SEED_FIELDS}
    item["cities"] = list(cities)
    for key, value in list(item.items()):
        if key != "cities" and isinstance(value, str):
            item[key] = strip_promo(value)
    item["note"] = public_note(str(item.get("note") or ""))
    item["source"] = ""
    if not item.get("fingerprint"):
        item["fingerprint"] = fingerprint(item["company"], item["title"], item["apply_url"])
    return item


def save_jobs(rows: List[Dict[str, Any]]) -> int:
    from qiutou import db

    unique: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        unique[row["fingerprint"]] = row
    rows = list(unique.values())
    if not rows:
        return 0
    with db.connect() as conn:
        conn.execute("DELETE FROM jobs")
        conn.executemany(
            """
            INSERT INTO jobs(
                fingerprint, company, title, apply_url, notice_url, cities_json,
                industry, nature, education, major, deadline, batch, cohort, exam,
                note, source, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    r["fingerprint"],
                    r["company"],
                    r["title"],
                    r["apply_url"],
                    r["notice_url"],
                    json.dumps(r["cities"], ensure_ascii=False),
                    r["industry"],
                    r["nature"],
                    r["education"],
                    r["major"],
                    r["deadline"],
                    r["batch"],
                    r["cohort"],
                    r["exam"],
                    r["note"],
                    r["source"],
                    r["updated_at"],
                )
                for r in rows
            ],
        )
    return len(rows)


def purge_instruction_jobs() -> int:
    from qiutou import db

    with db.connect() as conn:
        cur = conn.execute(
            """
            DELETE FROM jobs
            WHERE company LIKE '%使用说明%'
               OR company LIKE '%筛选前%'
               OR company LIKE '%表格说明%'
            """
        )
        return cur.rowcount


def export_jobs_seed() -> int:
    from qiutou import db
    from qiutou.paths import JOBS_SEED_PATH

    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM jobs ORDER BY company, title").fetchall()
    items = []
    for row in rows:
        data = {k: row[k] for k in row.keys()}
        data["cities"] = json.loads(data.pop("cities_json") or "[]")
        data.pop("id", None)
        item = job_to_seed_item(data)
        if is_instruction_row(item["company"]):
            continue
        items.append(item)
    JOBS_SEED_PATH.write_text(
        json.dumps(items, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    return len(items)


def load_jobs_seed_if_empty() -> int:
    from qiutou import db
    from qiutou.paths import JOBS_SEED_PATH

    if not JOBS_SEED_PATH.exists():
        return 0
    with db.connect() as conn:
        count = conn.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"]
    if count:
        return 0
    payload = json.loads(JOBS_SEED_PATH.read_text(encoding="utf-8"))
    rows = []
    for raw in payload:
        item = job_to_seed_item(raw)
        if not item["company"] or is_instruction_row(item["company"]):
            continue
        rows.append(item)
    return save_jobs(rows)
