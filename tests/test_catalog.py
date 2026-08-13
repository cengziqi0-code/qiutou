import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_companies_are_https_and_unique():
    data = json.loads((ROOT / "data" / "companies.json").read_text(encoding="utf-8"))
    assert len(data) >= 20
    ids = [row["id"] for row in data]
    assert len(ids) == len(set(ids))
    for row in data:
        assert row["url"].startswith("https://")
        assert row["name"]
        assert row["tags"]
        assert row["cities"]
