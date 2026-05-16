# app/config.py
from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
  # Database
  database_url: str = "sqlite:///./supermarket.db"

  # Security
  secret_key: str = "your-secret-key-here-change-in-production"
  algorithm: str = "HS256"
  access_token_expire_minutes: int = 30

  # AI Settings
  openai_api_key: Optional[str] = None
  ai_model_path: str = "ai_models/"

  # Business Settings
  tax_rate: float = 0.08  # 8%
  currency: str = "USD"

  class Config:
    env_file = ".env"


settings = Settings()