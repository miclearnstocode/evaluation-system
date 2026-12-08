"""Encrypt existing response rows with the API offline. Run as a module."""

import json

from .app import create_app
from .database import connection, fetch_all
from .response_crypto import response_link, seal, unseal


TEXT_COLUMN = "MEDIUMTEXT CHARACTER SET ascii COLLATE ascii_bin"
LINK_COLUMN = "CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL"

# Names in these statements are fixed schema identifiers.
TABLES = {
    "evaluator_answers": (
        "answer_payload", "answer_value", "submission_token",
        "fk_answers_participation",
    ),
    "evaluator_response_scores": (
        "score_payload", "section_scores", "score_link_token",
        "fk_scores_participation",
    ),
    "comments": (
        "encrypted_comment_text", "comment_text", "submission_token",
        "fk_comments_participation",
    ),
}


def _columns(cursor, table):
    return {row["Field"]: row for row in fetch_all(cursor, f"SHOW COLUMNS FROM {table}")}


def _prepare(cursor, table, columns):
    payload, legacy, link, foreign_key = TABLES[table]
    if table == "comments" and "created_at" not in columns and payload not in columns:
        return False
    if legacy not in columns:
        return False
    if payload not in columns:
        cursor.execute(
            f"ALTER TABLE {table} DROP FOREIGN KEY {foreign_key}, "
            f"MODIFY COLUMN {link} {LINK_COLUMN}, ADD COLUMN {payload} {TEXT_COLUMN} NULL"
        )
    return True


def _legacy_payload(table, row):
    if table == "comments":
        return "comment", row["comment_text"]
    if table == "evaluator_answers":
        return "answer", {
            "value": json.loads(row["answer_value"]),
            "score": float(row["score"]) if row["score"] is not None else None,
        }
    return "scores", {
        "total_score": float(row["total_score"]),
        "mean_score": float(row["mean_score"]),
        "section_count": row["section_count"],
        "section_scores": json.loads(row["section_scores"]),
    }


def _encrypt_rows(cursor, table):
    payload, _, link, _ = TABLES[table]
    last_id = 0
    while True:
        rows = fetch_all(
            cursor,
            f"SELECT * FROM {table} WHERE id > %s AND {payload} IS NULL ORDER BY id LIMIT 500",
            (last_id,),
        )
        if not rows:
            break
        updates = []
        for row in rows:
            field, value = _legacy_payload(table, row)
            updates.append((seal(field, value), response_link(row[link]), row["id"]))
        cursor.executemany(f"UPDATE {table} SET {payload} = %s, {link} = %s WHERE id = %s", updates)
        last_id = rows[-1]["id"]


def _finalize(cursor, table):
    if table == "comments":
        cursor.execute(
            f"ALTER TABLE comments DROP COLUMN comment_text, "
            f"CHANGE COLUMN encrypted_comment_text comment_text {TEXT_COLUMN} NOT NULL, "
            "DROP COLUMN created_at"
        )
    elif table == "evaluator_answers":
        cursor.execute(
            f"ALTER TABLE evaluator_answers MODIFY COLUMN answer_payload {TEXT_COLUMN} NOT NULL, "
            "DROP FOREIGN KEY fk_answers_option, DROP COLUMN selected_option_id, "
            "DROP COLUMN answer_value, DROP COLUMN score, DROP COLUMN created_at"
        )
    elif table == "evaluator_response_scores":
        cursor.execute(
            f"ALTER TABLE evaluator_response_scores MODIFY COLUMN score_payload {TEXT_COLUMN} NOT NULL, "
            "DROP COLUMN total_score, DROP COLUMN mean_score, DROP COLUMN section_count, "
            "DROP COLUMN section_scores"
        )


def _verify_key(cursor, table, prepared):
    payload = TABLES[table][0] if table != "comments" or prepared else "comment_text"
    field = {"evaluator_answers": "answer", "evaluator_response_scores": "scores", "comments": "comment"}[table]
    cursor.execute(f"SELECT {payload} FROM {table} WHERE {payload} IS NOT NULL LIMIT 1")
    existing = cursor.fetchone()
    if existing:
        unseal(field, existing[payload])


def migrate():
    app = create_app()
    with app.app_context(), connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            prepared = {}
            for table in TABLES:
                columns = _columns(cursor, table)
                prepared[table] = _prepare(cursor, table, columns)
                _verify_key(cursor, table, prepared[table])
            conn.commit()
            conn.start_transaction()
            for table, needs_conversion in prepared.items():
                if needs_conversion:
                    _encrypt_rows(cursor, table)
            conn.commit()
            for table, needs_conversion in prepared.items():
                if needs_conversion:
                    _finalize(cursor, table)
            cursor.execute("DROP TABLE IF EXISTS answer_tallies")
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()


if __name__ == "__main__":
    migrate()
    print("Response encryption migration completed.")
