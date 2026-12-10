import time
from datetime import timedelta

import lancedb
from constants import R2_ACCESS_KEY_ID, R2_ENDPOINT, R2_REGION, R2_SECRET_ACCESS_KEY
from utils.logger import logThis


class TTLCache:
    def __init__(self, ttl=180):
        self.ttl = ttl
        self.cache = {}

    def get(self, key):
        if key not in self.cache:
            return None

        value, timestamp = self.cache[key]
        if time.time() - timestamp > self.ttl:
            self.cache.pop(key, None)
            return None

        return value

    def put(self, key, value):
        self.cache[key] = (value, time.time())


# Create cache instances
_db_cache = TTLCache(ttl=180)
_table_cache = TTLCache(ttl=180)


def get_db_connection(database: str) -> lancedb.DBConnection:
    """Get cached database connection with 3-minute expiry"""
    cached = _db_cache.get(database)
    if cached:
        return cached

    if database.startswith(("s3://", "r2://")):
        region = "us-east-1" if R2_REGION in (None, "", "auto") else R2_REGION
        storage_options = {
            "aws_region": region,
            "region": region,
            "aws_access_key_id": R2_ACCESS_KEY_ID,
            "aws_secret_access_key": R2_SECRET_ACCESS_KEY,
        }
        if R2_ENDPOINT:
            storage_options.update(
                {
                    "endpoint": R2_ENDPOINT,
                    "aws_endpoint": R2_ENDPOINT,
                    "aws_virtual_hosted_style": "false",
                    "virtual_hosted_style_request": "false",
                }
            )
        connection = lancedb.connect(
            database,
            storage_options=storage_options,
            read_consistency_interval=timedelta(seconds=1),
        )
    else:
        connection = lancedb.connect(
            database, read_consistency_interval=timedelta(seconds=1)
        )
    _db_cache.put(database, connection)
    return connection


def get_table(database: str, table_name: str, max_retries=3, delay=0.25):
    """Fetch table from LanceDB with S3 retry handling and caching."""
    key = f"{database}:{table_name}"
    cached = _table_cache.get(key)
    if cached:
        return cached

    db = get_db_connection(database)

    for i in range(max_retries):
        try:
            table = db.open_table(table_name)
            _table_cache.put(key, table)
            return table
        except ValueError as error:
            if f"Table '{table_name}' was not found" in str(error):
                return None
            raise
        except Exception as e:
            logThis.warning(f"Attempt {i + 1}: Table not ready yet: {e}")
            if i + 1 < max_retries:
                time.sleep(delay)

    raise RuntimeError(f"Failed to load table {table_name} after {max_retries} retries")
