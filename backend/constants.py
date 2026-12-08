import os
from pathlib import Path

from utils.env_config import init_env

init_env()
# env variables
API_PREFIX = os.getenv("API_PREFIX", "/api/v1")
CDN_URL = os.getenv("R2_PUBLIC_CDN", "https://assets.threadzip.com")
R2_BUCKET_NAME = os.getenv("R2_BUCKET_NAME")
R2_ENDPOINT = os.getenv("R2_ENDPOINT")
R2_REGION = os.getenv("R2_REGION", "auto")
R2_ACCESS_KEY_ID = os.getenv("R2_ACCESS_KEY_ID")
R2_SECRET_ACCESS_KEY = os.getenv("R2_SECRET_ACCESS_KEY")
BUCKET_NAME = R2_BUCKET_NAME

ENVIRONMENT = os.getenv("ENVIRONMENT", "development").strip().lower()
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
API_KEY = os.getenv("INTERNAL_API_KEY", "abcd1234")
IMAGE_SIGNING_SECRET = os.getenv("IMAGE_SIGNING_SECRET", "")

IS_PROD = ENVIRONMENT == "production"
IS_DEV = ENVIRONMENT in {"development", "dev", "local"}


PROJECT_DIR = Path(__file__).parent
RELATIVE_GENERATED_FOLDER = f"s3://{R2_BUCKET_NAME}/images/"
ASSETS = PROJECT_DIR / "assets"
UPLOAD_FOLDER_FABRIC = ASSETS / "search"
IMAGE_DIR = ASSETS / "images"
AUDIO_DIR = ASSETS / "audios"
CACHE_DIR = Path.home() / ".cache" / "tz_fabric"

TABLE_NAME = os.getenv("FABRIC_LANCEDB_TABLE", "fabric_table")
MCP_URL = "http://localhost:8002/mcp/sse?transport=sse"
ALLOWED_EXTENSIONS: set[str] = {"jpg", "jpeg", "png", "webp", "avif", "bmp"}


print(f"Running in {ENVIRONMENT} environment")

MODELS = {
    "best.pt": {
        "source": "github",
        "api_url": "https://api.github.com/repos/recursivezero/tz-script/releases/tags/v3.5.0",
    },
}
_default_database_path = (
    f"s3://{R2_BUCKET_NAME}/table"
    if R2_BUCKET_NAME
    else str(PROJECT_DIR / "database")
)
DATABASE_PATH = os.getenv("FABRIC_LANCEDB_URI", _default_database_path)
FABRIC_COLLECTION = "fabric_data"
PROCESSING_TIMES_COLLECTION = "fabric_log"

REQUIRED_DIRS = [
    ASSETS,
    IMAGE_DIR,
    AUDIO_DIR,
    CACHE_DIR,
    UPLOAD_FOLDER_FABRIC,
]


def ensure_directories():
    for path in REQUIRED_DIRS:
        try:
            path.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            raise RuntimeError(f"Cannot create directory: {path}") from e


ensure_directories()
