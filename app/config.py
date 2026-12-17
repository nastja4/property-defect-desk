"""Settings from .env: reference date, paths, AI model.

Environment variables are read only here. All other code uses `settings`.
"""

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

PROJECT_DIR = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    reference_date: date
    data_dir: Path
    db_path: Path
    upload_dir: Path
    ollama_url: str
    ollama_model: str


def env_file(folder: Path) -> Path:
    """.env if it exists, otherwise .env.example (freshly cloned project)."""
    own = folder / ".env"
    return own if own.exists() else folder / ".env.example"


def load_settings() -> Settings:
    """Read the env file. Variables that are already set take precedence."""
    load_dotenv(env_file(PROJECT_DIR))
    return Settings(
        reference_date=date.fromisoformat(os.environ["REFERENCE_DATE"]),
        data_dir=PROJECT_DIR / os.environ["DATA_DIR"],
        db_path=PROJECT_DIR / os.environ["DB_PATH"],
        upload_dir=PROJECT_DIR / os.environ["UPLOAD_DIR"],
        ollama_url=os.environ["OLLAMA_URL"],
        ollama_model=os.environ["OLLAMA_MODEL"],
    )


settings = load_settings()
