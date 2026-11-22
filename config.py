import os
from dotenv import load_dotenv

load_dotenv()

LOW_STOCK_THRESHOLD = 10


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY") or os.urandom(32)
    DEBUG = os.getenv("FLASK_DEBUG", "false").strip().lower() in {"1", "true", "yes"}
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "inventory_sales_db")
    DB_PORT = int(os.getenv("DB_PORT", "3306"))