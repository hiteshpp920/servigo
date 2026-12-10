"""Create the ServiGo tables in the database set in .env (run once).

Usage:  python setup_db.py
Reads DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME and DB_SSL_CA from .env,
then runs schema.sql against that server.
"""
import os
import re

import mysql.connector
from dotenv import load_dotenv

load_dotenv()

config = {
    "host": os.environ.get("DB_HOST", "localhost"),
    "port": int(os.environ.get("DB_PORT", "3306")),
    "user": os.environ.get("DB_USER", "root"),
    "password": os.environ.get("DB_PASSWORD"),
}
if os.environ.get("DB_SSL_CA"):
    config["ssl_ca"] = os.environ["DB_SSL_CA"]
    config["ssl_verify_cert"] = True
    config["ssl_verify_identity"] = True

db_name = os.environ.get("DB_NAME", "servigo_db")

with open(os.path.join(os.path.dirname(__file__), "schema.sql"), encoding="utf-8") as f:
    sql = f.read()

# Drop comment lines and split into single statements
sql = "\n".join(line for line in sql.splitlines() if not line.strip().startswith("--"))
statements = [s.strip() for s in sql.split(";") if s.strip()]

conn = mysql.connector.connect(**config)
cursor = conn.cursor()
for stmt in statements:
    # Use the database name from .env instead of the one hard-coded in schema.sql
    stmt = re.sub(r"\bservigo_db\b", db_name, stmt)
    cursor.execute(stmt)
    print("OK:", stmt.splitlines()[0][:70])
conn.commit()
cursor.close()
conn.close()
print("Done. Tables are ready in database:", db_name)