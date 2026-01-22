from pathlib import Path

# Project root = .../examen
PROJECT_ROOT: Path = Path(__file__).resolve().parents[3]

# Data directory = .../examen/data
DATA_DIR: Path = PROJECT_ROOT / "data"
