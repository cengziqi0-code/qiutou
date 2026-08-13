from qiutou.keywords import extract_keywords
from qiutou.match import score_company, score_job


def test_extracts_skills_direction_and_city():
    text = "金融学本科，熟悉 Python 与 Excel，在深圳做过数据分析，能写基础 SQL。"
    kw = extract_keywords(text)
    assert "Python" in kw["skills"]
    assert "Excel" in kw["skills"]
    assert "SQL" in kw["skills"]
    assert "数据分析" in kw["directions"]
    assert "深圳" in kw["cities"]
    assert "本科" in kw["degrees"]


def test_does_not_match_partial_ascii_noise():
    text = "学习过 pyspark 之外的课程安排。"
    kw = extract_keywords(text)
    assert "Python" not in kw["skills"]


def test_score_ranks_overlapping_company_higher():
    resume = {
        "all": ["数据分析", "Python", "深圳"],
        "cities": ["深圳"],
        "skills": ["Python"],
        "directions": ["数据分析"],
    }
    fit = {
        "tags": ["数据分析", "产品"],
        "keywords": ["Python", "SQL"],
        "cities": ["深圳", "广州"],
    }
    miss = {
        "tags": ["算法"],
        "keywords": ["C++"],
        "cities": ["北京"],
    }
    assert score_company(resume, fit)["score"] > score_company(resume, miss)["score"]


def test_job_score_explains_city_blocker():
    resume = {
        "all": ["数据分析", "Python", "深圳"],
        "cities": ["深圳"],
        "skills": ["Python"],
        "directions": ["数据分析"],
    }
    job = {
        "company": "示例",
        "title": "算法工程师",
        "industry": "互联网",
        "cities": ["北京"],
        "education": "硕士及以上",
        "deadline": "尽快投递",
    }
    result = score_job(resume, job)
    assert any("地点对不上" in x for x in result["blockers"])
    assert not any("学历" in x for x in result["blockers"])
    assert result["score"] <= 32


def test_job_score_flags_education_gap():
    resume = {
        "all": ["数据分析", "Python"],
        "cities": [],
        "skills": ["Python"],
        "directions": ["数据分析"],
        "degrees": ["本科"],
    }
    job = {
        "company": "示例",
        "title": "数据分析",
        "industry": "互联网",
        "cities": [],
        "education": "硕士及以上",
        "deadline": "尽快投递",
    }
    result = score_job(resume, job)
    assert any("学历不够" in x for x in result["blockers"])
    assert result["score"] <= 32
