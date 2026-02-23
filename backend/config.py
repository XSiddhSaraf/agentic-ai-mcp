"""
Configuration management using Pydantic Settings.
All values are read from environment variables or a .env file.
"""
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Gemini LLM
    gemini_api_key: str = ""

    # Twitter / X API v2
    twitter_bearer_token: str = ""
    twitter_api_key: str = ""
    twitter_api_secret: str = ""
    twitter_access_token: str = ""
    twitter_access_token_secret: str = ""

    # Reddit (PRAW)
    reddit_client_id: str = ""
    reddit_client_secret: str = ""
    reddit_user_agent: str = "AgenticAI/1.0"

    # App settings
    workspace_dir: str = "./workspace"
    app_port: int = 8000
    frontend_url: str = "http://localhost:3000"
    debug: bool = False

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
