import os
from pathlib import Path
from pydantic_settings import BaseSettings


BASE_DIR = Path(__file__).resolve().parent.parent
_RAW_DATA_DIR = os.environ.get("VBI_DATA_DIR", "").strip()
DATA_DIR = Path(_RAW_DATA_DIR).expanduser().resolve() if _RAW_DATA_DIR else BASE_DIR


class Settings(BaseSettings):
    APP_NAME: str = "V Business Intelligence"
    APP_VERSION: str = "1.0.0"

    # Paths
    BASE_DIR: Path = BASE_DIR
    DATA_DIR: Path = DATA_DIR
    MODELS_DIR: Path = DATA_DIR / "models" if _RAW_DATA_DIR and (DATA_DIR / "models").exists() else BASE_DIR / "models"
    EMBEDDINGS_DIR: Path = BASE_DIR / "models" / "embeddings"
    MLX_MODELS_DIR: Path = BASE_DIR / "models" / "mlx"
    KNOWLEDGE_LIBRARY_DIR: Path = (
        DATA_DIR / "knowledge_library"
        if _RAW_DATA_DIR and (DATA_DIR / "knowledge_library").exists()
        else BASE_DIR / "knowledge_library"
    )
    DATASETS_DIR: Path = DATA_DIR / "datasets" if _RAW_DATA_DIR else BASE_DIR / "datasets"
    OUTPUTS_DIR: Path = DATA_DIR / "outputs"
    DATABASE_DIR: Path = DATA_DIR / "database"
    CHROMA_DIR: Path = DATA_DIR / "database" / "chroma"
    SQLITE_PATH: Path = DATA_DIR / "database" / "vbi.db"
    BACKUPS_DIR: Path = DATA_DIR / "backups"
    LOGS_DIR: Path = DATA_DIR / "logs"

    # Offline & Security
    OFFLINE_MODE: bool = True
    ALLOW_EXTERNAL_NETWORK: bool = False

    # Local Ollama Inference
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    DEFAULT_MODEL: str = "qwen3:8b"
    FAST_MODEL: str = "qwen3:4b"
    DEFAULT_NUM_CTX: int = 8192
    MAX_NUM_CTX: int = 16384
    OLLAMA_TIMEOUT_SECONDS: float = 360.0

    # Local Embeddings
    EMBEDDING_MODEL_NAME: str = "BAAI/bge-small-en-v1.5"
    EMBEDDING_LOCAL_PATH: Path = BASE_DIR / "models" / "embeddings" / "bge-small-en-v1.5"

    # Resource Management (16 GB Unified Memory M5)
    TOTAL_RAM_GB: float = 16.0
    RAM_WARNING_PERCENT: float = 88.0
    RAM_CRITICAL_PERCENT: float = 95.0
    MIN_FREE_DISK_GB: float = 5.0

    # Chunking
    CHUNK_SIZE_CHARS: int = 1200
    CHUNK_OVERLAP_CHARS: int = 200

    class Config:
        env_prefix = "VBI_"


settings = Settings()
