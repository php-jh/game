"""Apply one SQL migration file using the server/.env database settings."""
import sys
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))

if len(sys.argv) != 2:
    raise SystemExit("Usage: python migrate.py ../database/migrations/007_retention_operations.sql")

migration = Path(sys.argv[1]).resolve()
statements = []
for raw in migration.read_text(encoding="utf-8").split(";"):
    lines = [line for line in raw.splitlines() if not line.lstrip().startswith("--")]
    statement = "\n".join(lines).strip()
    if statement:
        statements.append(statement)

connection = mysql.connector.connect(
    host=__import__("os").getenv("DB_HOST", "127.0.0.1"),
    port=int(__import__("os").getenv("DB_PORT", "3306")),
    user=__import__("os").getenv("DB_USER", "fruit_app"),
    password=__import__("os").getenv("DB_PASSWORD", ""),
    database=__import__("os").getenv("DB_NAME", "fruit_game"),
    charset="utf8mb4",
    autocommit=False,
)
try:
    cursor = connection.cursor()
    for statement in statements:
        cursor.execute(statement)
    connection.commit()
    print(f"Applied {migration.name} ({len(statements)} statements)")
except Exception:
    connection.rollback()
    raise
finally:
    connection.close()
