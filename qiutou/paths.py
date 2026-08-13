from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
WEB_DIR = ROOT / "web"
COMPANIES_PATH = DATA_DIR / "companies.json"
LEXICON_PATH = DATA_DIR / "lexicon.json"
JOBS_SEED_PATH = DATA_DIR / "jobs-seed.json"
DB_PATH = DATA_DIR / "qiutou.db"
UPLOAD_DIR = DATA_DIR / "uploads"


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
