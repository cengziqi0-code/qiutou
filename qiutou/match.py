from __future__ import annotations

from typing import Any, Optional, List, Dict, Tuple

DEGREE_RANK = (
    ("博士", 4),
    ("硕士", 3),
    ("研究生", 3),
    ("本科", 2),
    ("学士", 2),
    ("大专", 1),
)


def _degree_rank(text: str) -> int:
    rank = 0
    for label, value in DEGREE_RANK:
        if label in (text or ""):
            rank = max(rank, value)
    return rank


def _label_for_rank(rank: int) -> str:
    for label, value in DEGREE_RANK:
        if value == rank:
            return label
    return ""


def resume_max_degree(resume_kw: Dict[str, Any]) -> Tuple[int, str]:
    blob = " ".join(resume_kw.get("degrees") or [])
    if not blob:
        blob = " ".join(resume_kw.get("all") or [])
    rank = _degree_rank(blob)
    return rank, _label_for_rank(rank)


def job_min_degree(education: str) -> Tuple[int, str]:
    text = education or ""
    if not text or "不限" in text:
        return 0, ""
    present = [(label, value) for label, value in DEGREE_RANK if label in text]
    if not present:
        return 0, ""
    label, value = min(present, key=lambda item: item[1])
    return value, label


def _overlap(resume_terms: list[str], company_terms: list[str]) -> list[str]:
    resume_set = {t.lower() for t in resume_terms}
    hits: list[str] = []
    seen: set[str] = set()
    for term in company_terms:
        key = term.lower()
        if key in seen:
            continue
        if key in resume_set or any(key in r.lower() or r.lower() in key for r in resume_terms if len(r) >= 2):
            hits.append(term)
            seen.add(key)
    return hits


def score_company(
    resume_kw: Optional[Dict[str, Any]],
    company: Dict[str, Any],
    preferred_cities: Optional[List[str]] = None,
    jd_text: Optional[str] = None,
) -> dict[str, Any]:
    """把简历关键词对上公司标签 / 可选 JD 文本，给出 0–100 分和命中原因。"""
    if not resume_kw:
        return {
            "score": 0,
            "hits": [],
            "city_hits": [],
            "jd_hits": [],
            "reasons": ["未选择简历，仅展示官网目录"],
        }

    all_terms: list[str] = list(resume_kw.get("all") or [])
    resume_cities: list[str] = list(resume_kw.get("cities") or [])
    company_tags = list(company.get("tags") or [])
    company_kw = list(company.get("keywords") or [])
    company_cities = list(company.get("cities") or [])

    tag_hits = _overlap(all_terms, company_tags)
    skill_hits = _overlap(all_terms, company_kw)
    city_pool = preferred_cities or resume_cities
    city_hits = _overlap(city_pool, company_cities) if city_pool else []

    jd_hits: list[str] = []
    if jd_text:
        blob = jd_text.lower()
        for term in all_terms:
            if term.lower() in blob and term not in jd_hits:
                jd_hits.append(term)

    score = 0
    score += min(40, len(tag_hits) * 12)
    score += min(35, len(skill_hits) * 7)
    if city_pool:
        score += 15 if city_hits else 0
    else:
        score += 5
    if jd_text:
        if jd_hits:
            score = min(100, 20 + len(jd_hits) * 8 + len(tag_hits) * 4)
        else:
            score = min(score, 25)

    score = max(0, min(100, score))
    reasons: list[str] = []
    if tag_hits:
        reasons.append("方向：" + "、".join(tag_hits[:6]))
    if skill_hits:
        reasons.append("技能：" + "、".join(skill_hits[:8]))
    if city_hits:
        reasons.append("城市：" + "、".join(city_hits[:6]))
    if jd_hits:
        reasons.append("JD 命中：" + "、".join(jd_hits[:8]))
    if not reasons:
        reasons.append("关键词重叠很少，适合当备选而不是主投")

    return {
        "score": score,
        "hits": tag_hits + skill_hits,
        "city_hits": city_hits,
        "jd_hits": jd_hits,
        "reasons": reasons,
    }


def score_job(
    resume_kw: Optional[Dict[str, Any]],
    job: Dict[str, Any],
    preferred_cities: Optional[List[str]] = None,
) -> dict[str, Any]:
    if not resume_kw:
        return {
            "score": 0,
            "hits": [],
            "city_hits": [],
            "blockers": [],
            "reasons": ["未选择简历，按导入顺序展示岗位"],
        }

    all_terms: list[str] = list(resume_kw.get("all") or [])
    resume_cities: list[str] = list(resume_kw.get("cities") or [])
    blob = " ".join(
        [
            job.get("company") or "",
            job.get("title") or "",
            job.get("industry") or "",
            job.get("nature") or "",
            job.get("major") or "",
            job.get("note") or "",
        ]
    )
    hits = [t for t in all_terms if t and t.lower() in blob.lower()]
    city_pool = preferred_cities or resume_cities
    city_hits = _overlap(city_pool, list(job.get("cities") or [])) if city_pool else []
    directions = list(resume_kw.get("directions") or [])
    title_hits = [t for t in directions if t and t in (job.get("title") or "")]

    score = min(50, len(hits) * 8)
    if title_hits:
        score += 18
    blockers: list[str] = []
    if city_pool:
        if city_hits:
            score += 20
        else:
            blockers.append("地点对不上（简历/偏好：" + "、".join(city_pool[:4]) + "）")
            score = min(score, 32)
    else:
        score += 5

    education = str(job.get("education") or "").strip()
    resume_rank, resume_degree = resume_max_degree(resume_kw)
    job_rank, job_degree = job_min_degree(education)
    if resume_rank and job_rank and resume_rank < job_rank:
        blockers.append(
            "学历不够（简历偏"
            + (resume_degree or "更低")
            + "，岗位要"
            + (job_degree or education)
            + "）"
        )
        score = min(score, 32)

    score = max(0, min(100, score))
    reasons: list[str] = []
    if title_hits:
        reasons.append("岗位方向：" + "、".join(title_hits[:6]))
    if hits:
        reasons.append("关键词：" + "、".join(hits[:8]))
    if city_hits:
        reasons.append("城市：" + "、".join(city_hits[:6]))
    if job.get("deadline"):
        reasons.append("截止：" + str(job["deadline"]))
    if not hits and not title_hits:
        reasons.append("和当前简历关键词重叠很少，不要当主投")

    return {
        "score": score,
        "hits": hits,
        "city_hits": city_hits,
        "blockers": blockers,
        "reasons": reasons,
    }
