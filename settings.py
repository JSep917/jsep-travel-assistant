"""配置：读环境变量与 .env，并在导入时校验。"""

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import model_validator
from dotenv import load_dotenv
from typing import Literal

load_dotenv()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- 模型服务 ---
    deepseek_api_key: str
    deepseek_base_url: str

    # --- 地图服务 ---
    amap_api_key: str

    # --- 持久化 ---
    database_backend: Literal["postgresql", "memory"] = "postgresql"
    postgresql_url: str = ""

    # --- 日志 ---
    log_level: str = "INFO"
    log_dir: str = "logs"

    @model_validator(mode="after")
    def _check_postgres(self) -> "Settings":
        """只有 postgres 后端才需要数据库地址"""
        if self.database_backend != "postgresql":
            return self

        if not self.postgresql_url:
            raise ValueError(
                "DATABASE_BACKEND=postgresql 时必须提供 POSTGRESQL_URL"
            )

        if not self.postgresql_url.startswith("postgresql://"):
            raise ValueError("POSTGRESQL_URL 应以 postgresql:// 开头")

        return self


settings = Settings()
