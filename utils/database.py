"""MySQL connection management.

The pool is deliberately created lazily.  This keeps ``flask --help`` and
unit tests usable when MySQL is not running, while still failing clearly on
the first request that needs the database.
"""

import os

from dotenv import load_dotenv
from mysql.connector import pooling


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(dotenv_path=os.path.join(PROJECT_ROOT, ".env"), override=False)
_pool = None


def get_connection():
    global _pool

    if _pool is None:
        required = ("DB_HOST", "DB_USER", "DB_PASSWORD", "DB_NAME")
        missing = [name for name in required if not os.getenv(name)]
        if missing:
            raise RuntimeError(
                "Missing database configuration: " + ", ".join(missing)
            )

        _pool = pooling.MySQLConnectionPool(
            pool_name="whatsapp_chatbot_pool",
            pool_size=int(os.getenv("DB_POOL_SIZE", "5")),
            host=os.environ["DB_HOST"],
            port=int(os.getenv("DB_PORT", "3306")),
            user=os.environ["DB_USER"],
            password=os.environ["DB_PASSWORD"],
            database=os.environ["DB_NAME"],
        )

    return _pool.get_connection()
