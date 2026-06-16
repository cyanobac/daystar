# config.py
import os

from dotenv import load_dotenv

# Load the .env file once at the application entry point
load_dotenv()


class Config:
    """Centralized configuration object."""

    MARIADB_ROOT_PASSWORD = os.getenv("MARIADB_ROOT_PASSWORD")
    MARIADB_USER = os.getenv("MARIADB_USER")
    MARIADB_PASSWORD = os.getenv("MARIADB_PASSWORD")
    MARIADB_DATABASE = os.getenv("MARIADB_DATABASE")
    MARIADB_PORT = int(os.getenv("MARIADB_PORT", "3307"))
    MARIADB_POOL_SIZE = int(os.getenv("MARIADB_POOL_SIZE", "5"))
    OURA_TOKEN = os.getenv("OURA_TOKEN")
    DEBUG = os.getenv("DEBUG", "False").lower() in ("true", "1", "t")
    LOCAL_TZ = os.getenv("LOCAL_TZ")


# Instantiate it so other modules can import the object directly
settings = Config()
