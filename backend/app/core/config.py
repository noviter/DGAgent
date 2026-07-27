from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel


ROOT_DIR = Path(__file__).resolve().parents[3]
DATA_DIR = ROOT_DIR / "data"


class Settings(BaseModel):
    app_name: str = "赣交智政：基于“三清两图”的交通政务知识服务智能体"
    app_env: str = "development"
    data_dir: Path = DATA_DIR
    api_prefix: str = "/api"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4.1-mini"
    web_username: str = "demo"
    web_password: str = "DGAgent@2026"
    web_token_secret: str = "dgagent-demo-token-secret"
    web_token_ttl_minutes: int = 720
    database_url: str = f"sqlite:///{(DATA_DIR / 'app.db').as_posix()}"
    fuseki_url: str = "http://127.0.0.1:3030"
    fuseki_dataset: str = "highway"
    cors_origins: list[str] = ["http://127.0.0.1:5173", "http://localhost:5173"]
    max_upload_bytes: int = 100 * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    load_dotenv(ROOT_DIR / ".env")
    return Settings(
        app_name=os.getenv("APP_NAME", "赣交智政：基于“三清两图”的交通政务知识服务智能体"),
        app_env=os.getenv("APP_ENV", "development"),
        openai_api_key=os.getenv("OPENAI_API_KEY", ""),
        openai_base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
        web_username=os.getenv("WEB_USERNAME", "demo"),
        web_password=os.getenv("WEB_PASSWORD", "DGAgent@2026"),
        web_token_secret=os.getenv("WEB_TOKEN_SECRET", "dgagent-demo-token-secret"),
        web_token_ttl_minutes=int(os.getenv("WEB_TOKEN_TTL_MINUTES", "720")),
        database_url=os.getenv("DATABASE_URL", f"sqlite:///{(DATA_DIR / 'app.db').as_posix()}"),
        fuseki_url=os.getenv("FUSEKI_URL", "http://127.0.0.1:3030").rstrip("/"),
        fuseki_dataset=os.getenv("FUSEKI_DATASET", "highway"),
        cors_origins=[item.strip() for item in os.getenv("CORS_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173").split(",") if item.strip()],
        max_upload_bytes=int(os.getenv("MAX_UPLOAD_BYTES", str(100 * 1024 * 1024))),
    )
