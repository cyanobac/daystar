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
    # Default 127.0.0.1 keeps host-side CLIs talking to the docker-mapped port;
    # the api container overrides this to the compose service name "dev-db".
    MARIADB_HOST = os.getenv("MARIADB_HOST", "127.0.0.1")
    MARIADB_PORT = int(os.getenv("MARIADB_PORT", "3307"))
    MARIADB_POOL_SIZE = int(os.getenv("MARIADB_POOL_SIZE", "5"))
    API_HOST = os.getenv("API_HOST", "127.0.0.1")
    API_PORT = int(os.getenv("API_PORT", "8000"))
    API_CORS_ORIGINS = os.getenv("API_CORS_ORIGINS", "http://localhost:5173")
    OURA_TOKEN = os.getenv("OURA_TOKEN")
    DEBUG = os.getenv("DEBUG", "False").lower() in ("true", "1", "t")
    LOCAL_TZ = os.getenv("LOCAL_TZ")


# Instantiate it so other modules can import the object directly
settings = Config()
