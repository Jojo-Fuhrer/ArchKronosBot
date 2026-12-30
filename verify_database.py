import sqlite3
from pathlib import Path

database_path = Path("data/archkronos.db")

if not database_path.exists():
    raise FileNotFoundError("Database file not found.")

connection = sqlite3.connect(database_path)

query = """
SELECT name
FROM sqlite_master
WHERE type = "table"
AND name NOT LIKE "sqlite_%"
ORDER BY name
"""

tables = connection.execute(query).fetchall()

connection.close()

print(f"Database: {database_path.resolve()}")
print(f"Tables found: {len(tables)}")

for table in tables:
    print("-", table[0])