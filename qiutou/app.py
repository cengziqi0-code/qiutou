from __future__ import annotations

import json
import re
import shutil
import uuid
from pathlib import Path
from typing import Any, Optional

from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from qiutou import db
from qiutou.jobs import (
    deadline_passed,
    load_jobs_seed_if_empty,
    parse_upload,
    purge_instruction_jobs,
    save_jobs,
)
from qiutou.keywords import extract_keywords
from qiutou.match import score_company, score_job
from qiutou.parse import extract_text, parse_html
from qiutou.paths import COMPANIES_PATH, UPLOAD_DIR, WEB_DIR, ensure_dirs


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_dirs()
    db.init_db()
    load_jobs_seed_if_empty()
    purge_instruction_jobs()
    yield


app = FastAPI(title="秋投", version="0.1.0", lifespan=lifespan)
_SAFE_NAME = re.compile(r"[^\w.\u4e00-\u9fff-]+")


class SettingsIn(BaseModel):
    cities: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)


class CompanyIn(BaseModel):
    name: str
    url: str
    industry: str = ""
    cities: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    note: str = ""


class ApplyIn(BaseModel):
    company_id: str = ""
    job_id: Optional[int] = None
    job_title: str = ""
    resume_id: Optional[int] = None
    note: str = ""


class ApplyPatch(BaseModel):
    note: Optional[str] = None
    job_title: Optional[str] = None


class JdFetchIn(BaseModel):
    url: str


class JdMatchIn(BaseModel):
    resume_id: int
    jd_text: str


def _load_builtin_companies() -> list[dict[str, Any]]:
    return json.loads(COMPANIES_PATH.read_text(encoding="utf-8"))


def _custom_companies() -> list[dict[str, Any]]:
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM custom_companies ORDER BY created_at DESC").fetchall()
    out = []
    for row in rows:
        item = db.row_to_dict(row)
        out.append(
            {
                "id": item["id"],
                "name": item["name"],
                "industry": item["industry"],
                "cities": json.loads(item["cities_json"]),
                "tags": json.loads(item["tags_json"]),
                "keywords": json.loads(item["keywords_json"]),
                "url": item["url"],
                "note": item["note"],
                "custom": True,
            }
        )
    return out


def _all_companies() -> list[dict[str, Any]]:
    builtin = [{**c, "custom": False} for c in _load_builtin_companies()]
    custom = _custom_companies()
    seen = {c["id"] for c in custom}
    return custom + [c for c in builtin if c["id"] not in seen]


def _applications_map() -> dict[str, list[dict[str, Any]]]:
    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT a.*, r.name AS resume_name
            FROM applications a
            LEFT JOIN resumes r ON r.id = a.resume_id
            ORDER BY a.applied_at DESC
            """
        ).fetchall()
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        item = db.row_to_dict(row)
        grouped.setdefault(item["company_id"], []).append(item)
    return grouped


def _get_settings() -> dict[str, Any]:
    with db.connect() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    data = {row["key"]: json.loads(row["value"]) for row in rows}
    return {
        "cities": data.get("cities", []),
        "tags": data.get("tags", []),
    }


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/lexicon")
def lexicon() -> dict[str, Any]:
    from qiutou.keywords import load_lexicon

    data = load_lexicon()
    return {
        "directions": data.get("directions", []),
        "cities": data.get("cities", []),
    }


@app.get("/api/settings")
def get_settings() -> dict[str, Any]:
    return _get_settings()


@app.put("/api/settings")
def put_settings(body: SettingsIn) -> dict[str, Any]:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            ("cities", json.dumps(body.cities, ensure_ascii=False)),
        )
        conn.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            ("tags", json.dumps(body.tags, ensure_ascii=False)),
        )
    return _get_settings()


@app.get("/api/resumes")
def list_resumes() -> list[dict[str, Any]]:
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT id, name, filename, keywords_json, created_at, length(text) AS chars FROM resumes ORDER BY created_at DESC"
        ).fetchall()
    out = []
    for row in rows:
        item = db.row_to_dict(row)
        item["keywords"] = json.loads(item.pop("keywords_json"))
        out.append(item)
    return out


@app.post("/api/resumes")
async def upload_resume(
    file: UploadFile = File(...),
    name: Optional[str] = Form(default=None),
) -> dict[str, Any]:
    if not file.filename:
        raise HTTPException(400, "缺少文件名")
    suffix = Path(file.filename).suffix.lower()
    if suffix not in {".pdf", ".docx", ".html", ".htm", ".md", ".txt"}:
        raise HTTPException(400, "仅支持 PDF / Word / HTML / Markdown / TXT")
    ensure_dirs()
    stored = UPLOAD_DIR / f"{uuid.uuid4().hex}{suffix}"
    with stored.open("wb") as fh:
        shutil.copyfileobj(file.file, fh)
    try:
        text = extract_text(stored)
    except Exception as exc:
        stored.unlink(missing_ok=True)
        raise HTTPException(400, str(exc)) from exc
    keywords = extract_keywords(text)
    display = (name or Path(file.filename).stem).strip() or "未命名简历"
    created = db.local_now()
    with db.connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO resumes(name, filename, stored_path, text, keywords_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                display,
                file.filename,
                str(stored),
                text,
                json.dumps(keywords, ensure_ascii=False),
                created,
            ),
        )
        resume_id = cur.lastrowid
    return {
        "id": resume_id,
        "name": display,
        "filename": file.filename,
        "keywords": keywords,
        "created_at": created,
        "chars": len(text),
    }


def _job_row(row: Any) -> dict[str, Any]:
    item = db.row_to_dict(row)
    item["cities"] = json.loads(item.pop("cities_json"))
    item["apply_id"] = f"job:{item['id']}"
    return item


@app.get("/api/jobs/meta")
def jobs_meta() -> dict[str, Any]:
    with db.connect() as conn:
        count = conn.execute("SELECT COUNT(*) AS n FROM jobs").fetchone()["n"]
        industries = [
            r["industry"]
            for r in conn.execute(
                "SELECT DISTINCT industry FROM jobs WHERE industry != '' ORDER BY industry"
            ).fetchall()
        ]
        cities: set[str] = set()
        for r in conn.execute("SELECT cities_json FROM jobs").fetchall():
            cities.update(json.loads(r["cities_json"] or "[]"))
        years: set[str] = set()
        for r in conn.execute("SELECT DISTINCT cohort FROM jobs WHERE cohort != ''").fetchall():
            years.update(re.findall(r"20\d{2}", r["cohort"] or ""))
    return {
        "count": count,
        "industries": industries,
        "cities": sorted(cities),
        "cohorts": sorted(years),
    }


@app.post("/api/jobs/import")
async def import_jobs(file: UploadFile = File(...)) -> dict[str, Any]:
    if not file.filename:
        raise HTTPException(400, "缺少文件名")
    payload = await file.read()
    try:
        rows = parse_upload(file.filename, payload)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    imported = save_jobs(rows)
    if not imported:
        raise HTTPException(400, "没有读到岗位。请确认表格有「公司名称」列")
    return {"imported": imported}


@app.get("/api/jobs")
def list_jobs(
    resume_id: Optional[int] = None,
    city: Optional[str] = None,
    industry: Optional[str] = None,
    cohort: Optional[str] = None,
    education: Optional[str] = None,
    q: Optional[str] = None,
    hide_applied: bool = False,
    hide_expired: bool = False,
    min_score: int = Query(default=0, ge=0, le=100),
    limit: int = Query(default=40, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    resume_kw = None
    if resume_id is not None:
        with db.connect() as conn:
            row = conn.execute("SELECT keywords_json FROM resumes WHERE id=?", (resume_id,)).fetchone()
        if not row:
            raise HTTPException(404, "简历不存在")
        resume_kw = json.loads(row["keywords_json"])
    settings = _get_settings()
    applied = _applications_map()
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM jobs").fetchall()
    scored = []
    for row in rows:
        job = _job_row(row)
        if city and city not in job["cities"]:
            continue
        if industry and industry not in (job["industry"] or ""):
            continue
        if cohort and cohort not in (job.get("cohort") or ""):
            continue
        if education and education not in (job.get("education") or ""):
            continue
        if hide_expired and deadline_passed(job.get("deadline") or ""):
            continue
        if q:
            blob = " ".join([job["company"], job["title"], job["industry"], job["nature"], job["note"]])
            if q.lower() not in blob.lower():
                continue
        apps = applied.get(job["apply_id"], [])
        if hide_applied and apps:
            continue
        matched = score_job(resume_kw, job, preferred_cities=settings["cities"])
        if matched["score"] < min_score:
            continue
        scored.append({**job, **matched, "applied": bool(apps), "applications": apps})
    scored.sort(key=lambda x: (-x["score"], x["company"]))
    total = len(scored)
    return {
        "total": total,
        "resume_id": resume_id,
        "items": scored[offset : offset + limit],
    }


@app.delete("/api/resumes/{resume_id}")
def delete_resume(resume_id: int) -> dict[str, bool]:
    with db.connect() as conn:
        row = conn.execute("SELECT stored_path FROM resumes WHERE id=?", (resume_id,)).fetchone()
        if not row:
            raise HTTPException(404, "简历不存在")
        conn.execute("DELETE FROM resumes WHERE id=?", (resume_id,))
        conn.execute("UPDATE applications SET resume_id=NULL WHERE resume_id=?", (resume_id,))
    Path(row["stored_path"]).unlink(missing_ok=True)
    return {"ok": True}


@app.get("/api/companies")
def list_companies(
    resume_id: Optional[int] = None,
    city: Optional[str] = None,
    tag: Optional[str] = None,
    q: Optional[str] = None,
    hide_applied: bool = False,
    min_score: int = Query(default=0, ge=0, le=100),
) -> dict[str, Any]:
    resume_kw = None
    if resume_id is not None:
        with db.connect() as conn:
            row = conn.execute("SELECT keywords_json FROM resumes WHERE id=?", (resume_id,)).fetchone()
        if not row:
            raise HTTPException(404, "简历不存在")
        resume_kw = json.loads(row["keywords_json"])

    settings = _get_settings()
    preferred_cities = settings["cities"]
    applied = _applications_map()
    results = []
    for company in _all_companies():
        if city and city not in company.get("cities", []):
            continue
        if tag and tag not in company.get("tags", []):
            continue
        if q:
            blob = " ".join(
                [
                    company["name"],
                    company.get("industry", ""),
                    " ".join(company.get("tags") or []),
                    company.get("note") or "",
                ]
            )
            if q.lower() not in blob.lower():
                continue
        apps = applied.get(company["id"], [])
        if hide_applied and apps:
            continue
        matched = score_company(resume_kw, company, preferred_cities=preferred_cities)
        if matched["score"] < min_score:
            continue
        results.append(
            {
                **company,
                **matched,
                "applied": bool(apps),
                "applications": apps,
            }
        )
    results.sort(key=lambda x: (-x["score"], x["name"]))
    return {
        "total": len(results),
        "resume_id": resume_id,
        "items": results,
    }


@app.post("/api/companies")
def add_company(body: CompanyIn) -> dict[str, Any]:
    slug = _SAFE_NAME.sub("-", body.name.strip()).strip("-").lower() or uuid.uuid4().hex[:8]
    cid = f"custom-{slug}-{uuid.uuid4().hex[:6]}"
    created = db.local_now()
    with db.connect() as conn:
        conn.execute(
            """
            INSERT INTO custom_companies(id, name, industry, cities_json, tags_json, keywords_json, url, note, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                cid,
                body.name.strip(),
                body.industry.strip(),
                json.dumps(body.cities, ensure_ascii=False),
                json.dumps(body.tags, ensure_ascii=False),
                json.dumps(body.keywords, ensure_ascii=False),
                body.url.strip(),
                body.note.strip(),
                created,
            ),
        )
    return {"id": cid, "created_at": created}


@app.delete("/api/companies/{company_id}")
def delete_company(company_id: str) -> dict[str, bool]:
    if not company_id.startswith("custom-"):
        raise HTTPException(400, "内置官网不能删，只能删自己添加的")
    with db.connect() as conn:
        cur = conn.execute("DELETE FROM custom_companies WHERE id=?", (company_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "自定义官网不存在")
    return {"ok": True}


@app.get("/api/applications")
def list_applications() -> list[dict[str, Any]]:
    companies = {c["id"]: c for c in _all_companies()}
    with db.connect() as conn:
        jobs = {f"job:{r['id']}": r for r in conn.execute("SELECT * FROM jobs").fetchall()}
        rows = conn.execute(
            """
            SELECT a.*, r.name AS resume_name
            FROM applications a
            LEFT JOIN resumes r ON r.id = a.resume_id
            ORDER BY a.applied_at DESC
            """
        ).fetchall()
    out = []
    for row in rows:
        item = db.row_to_dict(row)
        cid = item["company_id"]
        if cid in jobs:
            job = jobs[cid]
            item["company_name"] = job["company"]
            item["company_url"] = job["apply_url"] or job["notice_url"]
            item["job_title"] = item["job_title"] or job["title"]
        else:
            company = companies.get(cid, {})
            item["company_name"] = company.get("name", cid)
            item["company_url"] = company.get("url", "")
        out.append(item)
    return out


@app.post("/api/applications")
def mark_applied(body: ApplyIn) -> dict[str, Any]:
    company_id = body.company_id.strip()
    job_title = body.job_title.strip()
    if body.job_id is not None:
        company_id = f"job:{body.job_id}"
        with db.connect() as conn:
            job = conn.execute("SELECT title, apply_url FROM jobs WHERE id=?", (body.job_id,)).fetchone()
        if not job:
            raise HTTPException(404, "岗位不存在")
        job_title = job_title or job["title"]
    else:
        companies = {c["id"]: c for c in _all_companies()}
        if company_id not in companies and not company_id.startswith("job:"):
            raise HTTPException(404, "官网不在目录里")
    applied_at = db.local_now()
    with db.connect() as conn:
        try:
            cur = conn.execute(
                """
                INSERT INTO applications(company_id, job_title, resume_id, applied_at, note)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    company_id,
                    job_title,
                    body.resume_id,
                    applied_at,
                    body.note.strip(),
                ),
            )
        except Exception as exc:
            raise HTTPException(409, "这条已经勾过了") from exc
        app_id = cur.lastrowid
    return {"id": app_id, "applied_at": applied_at}


@app.patch("/api/applications/{app_id}")
def patch_application(app_id: int, body: ApplyPatch) -> dict[str, bool]:
    with db.connect() as conn:
        row = conn.execute("SELECT id FROM applications WHERE id=?", (app_id,)).fetchone()
        if not row:
            raise HTTPException(404, "记录不存在")
        if body.note is not None:
            conn.execute("UPDATE applications SET note=? WHERE id=?", (body.note, app_id))
        if body.job_title is not None:
            conn.execute("UPDATE applications SET job_title=? WHERE id=?", (body.job_title, app_id))
    return {"ok": True}


@app.delete("/api/applications/{app_id}")
def unmark_applied(app_id: int) -> dict[str, bool]:
    with db.connect() as conn:
        cur = conn.execute("DELETE FROM applications WHERE id=?", (app_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "记录不存在")
    return {"ok": True}


@app.post("/api/match-jd")
def match_jd(body: JdMatchIn) -> dict[str, Any]:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT keywords_json FROM resumes WHERE id=?", (body.resume_id,)
        ).fetchone()
    if not row:
        raise HTTPException(404, "简历不存在")
    keywords = json.loads(row["keywords_json"])
    blob = body.jd_text.lower()
    hits = [t for t in keywords.get("all") or [] if t.lower() in blob]
    missing = [t for t in keywords.get("all") or [] if t.lower() not in blob]
    score = min(100, 20 + len(hits) * 8) if hits else 0
    return {"score": score, "hits": hits, "missing": missing}


@app.post("/api/fetch-jd")
def fetch_jd(body: JdFetchIn) -> dict[str, str]:
    import httpx

    url = body.url.strip()
    if not url.startswith(("http://", "https://")):
        raise HTTPException(400, "URL 必须以 http(s) 开头")
    try:
        with httpx.Client(follow_redirects=True, timeout=15.0, headers={"User-Agent": "qiutou/0.1"}) as client:
            resp = client.get(url)
            resp.raise_for_status()
    except Exception as exc:
        raise HTTPException(502, f"抓取失败：{exc}") from exc
    text = parse_html(resp.text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return {"url": url, "text": text[:20000]}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/styles.css")
def styles() -> FileResponse:
    return FileResponse(WEB_DIR / "styles.css", media_type="text/css")


@app.get("/app.js")
def frontend_js() -> FileResponse:
    return FileResponse(WEB_DIR / "app.js", media_type="text/javascript")
