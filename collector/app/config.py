from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    ANALYSIS_URL: str = "http://analysis:8000"
    CONFIG_PATH: str = "/app/config/mmt-rca.yml"
    LOG_LEVEL: str = "INFO"

    model_config = {"env_prefix": "", "case_sensitive": True}
