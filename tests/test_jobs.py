from qiutou.jobs import deadline_passed, is_instruction_row, job_to_seed_item, parse_csv_text


def test_parses_job_csv_headers():
    text = (
        "公司名称,招聘岗位,投递链接,工作地点,行业分类,企业性质,学历要求,截止时间,届次\n"
        "科大讯飞,软件开发 / 算法工程师,https://join.iflytek.com/,合肥,IT/互联网/游戏,民企,本科/硕士,尽快投递,2027\n"
        ",空公司应被丢掉,https://example.com/,深圳,IT,民企,本科,2026-09-01,2026\n"
        "⚠筛选前先看使用说明！,说明,,北京,IT,民企,本科,尽快投递,2027\n"
    )
    rows = parse_csv_text(text)
    assert len(rows) == 1
    assert rows[0]["company"] == "科大讯飞"
    assert "算法" in rows[0]["title"]
    assert rows[0]["cities"] == ["合肥"]
    assert rows[0]["apply_url"].startswith("https://")


def test_skips_instruction_company():
    assert is_instruction_row("筛选前先看使用说明")
    assert not is_instruction_row("腾讯")


def test_deadline_passed():
    assert deadline_passed("2020-01-01")
    assert not deadline_passed("尽快投递")
    assert not deadline_passed("2099-12-31")


def test_seed_item_has_jobs_only():
    rows = parse_csv_text(
        "公司名称,招聘岗位,投递链接,工作地点,学历要求,截止时间\n"
        "科大讯飞,算法,https://join.iflytek.com/,合肥,本科,尽快投递\n"
    )
    item = job_to_seed_item(rows[0])
    assert item["company"] == "科大讯飞"
    assert item["cities"] == ["合肥"]
    assert item["source"] == ""
    assert "小红书" not in item["note"]
    for banned in ("text", "stored_path", "resume", "applied_at", "keywords_json"):
        assert banned not in item


def test_public_note_strips_shop_watermark():
    from qiutou.jobs import public_note

    assert public_note("小红书-某某的店唯一正版") == ""
    assert public_note("网申截止前先注册") == "网申截止前先注册"
    from qiutou.jobs import strip_promo

    assert "学姐" not in strip_promo("IT/互联网/游戏, 婉清学姐冲冲冲的店唯一正版")
    assert strip_promo("IT/互联网/游戏, 婉清学姐冲冲冲的店唯一正版") == "IT/互联网/游戏"
