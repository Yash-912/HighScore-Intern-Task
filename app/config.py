from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    mongodb_uri: str = "mongodb://localhost:27017"
    database_name: str = "adaptive_engine"
    openrouter_api_key: str = ""

    # Adaptive test parameters
    initial_theta: float = 0.0  # IRT scale centered at 0
    max_questions: int = 10
    se_threshold: float = 0.3  # Stop early if SE drops below this
    min_questions: int = 5  # Minimum questions before early stop
    allowed_origins: str = "*"  # Comma-separated origins, or "*" for dev

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
