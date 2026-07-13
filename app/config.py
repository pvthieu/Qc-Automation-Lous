from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
SPECS_DIR = DATA_DIR / "specs"
TEMPLATES_DIR = DATA_DIR / "templates"
JOBS_DIR = DATA_DIR / "jobs"

for _path in (DATA_DIR, SPECS_DIR, TEMPLATES_DIR, JOBS_DIR):
    _path.mkdir(parents=True, exist_ok=True)
