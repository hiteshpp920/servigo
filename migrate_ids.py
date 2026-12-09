"""One-time script: encrypts old plain-text Aadhaar/PAN values.

Run it from the project folder:
    python migrate_ids.py

Values that are already encrypted are skipped, so running it twice is safe.
You can delete this file once it has run.
"""
from app import get_db_connection, encrypt_id, clean_id


def main():
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT id, id_proof FROM providers WHERE id_proof IS NOT NULL AND id_proof <> ''")
    rows = cursor.fetchall()

    converted = 0
    for row in rows:
        value = row["id_proof"]
        if value.startswith("gAAAA"):      # already encrypted (Fernet token)
            continue
        plain = clean_id(value)
        cursor.execute(
            "UPDATE providers SET id_proof = %s, id_last4 = %s WHERE id = %s",
            (encrypt_id(plain), plain[-4:], row["id"])
        )
        converted += 1

    conn.commit()
    cursor.close()
    conn.close()
    print(f"Done. {converted} ID(s) encrypted, {len(rows) - converted} already encrypted.")


if __name__ == "__main__":
    main()