"""Backfill random response row IDs with the evaluation backend offline."""

from uuid import uuid4

from .database import connect


TABLES = ("evaluator_answers", "evaluator_response_scores", "comments")
BATCH_SIZE = 1000


def migrate():
    conn = connect("admin")
    try:
        cursor = conn.cursor()
        for table in TABLES:
            cursor.execute(
                "SELECT DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, COLLATION_NAME, EXTRA "
                "FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND COLUMN_NAME = 'id'",
                (table,),
            )
            column = cursor.fetchone()
            if column is None:
                raise RuntimeError(f"Missing {table}.id")
            if column != ("char", 36, "ascii_bin", ""):
                cursor.execute(
                    f"ALTER TABLE {table} MODIFY COLUMN id "
                    "CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL"
                )

            updated = 0
            while True:
                cursor.execute(
                    f"SELECT id FROM {table} WHERE id REGEXP '^[0-9]+$' LIMIT %s",
                    (BATCH_SIZE,),
                )
                rows = cursor.fetchall()
                if not rows:
                    break
                cursor.executemany(
                    f"UPDATE {table} SET id = %s WHERE id = %s",
                    [(str(uuid4()), old_id) for (old_id,) in rows],
                )
                updated += cursor.rowcount
                conn.commit()
            print(f"{table}: converted {updated} IDs.")
        cursor.close()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    migrate()
