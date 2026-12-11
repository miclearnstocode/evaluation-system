"""Run with response writers stopped, after encrypting all legacy responses."""

from secrets import token_hex

if __package__:
    from .database import connect
else:
    from database import connect


def migrate():
    conn = connect("admin")
    try:
        with conn.cursor() as cursor:
            cursor.execute("SHOW COLUMNS FROM participation LIKE 'submission_token'")
            if cursor.fetchone() is None:
                return False

            cursor.execute(
                "CREATE TEMPORARY TABLE response_rekey ("
                "old_key CHAR(64) CHARACTER SET ascii COLLATE ascii_bin PRIMARY KEY, "
                "new_key CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL UNIQUE"
                ") ENGINE=InnoDB"
            )
            conn.commit()
            conn.start_transaction()
            cursor.execute(
                "SELECT score_link_token FROM evaluator_response_scores "
                "UNION SELECT submission_token FROM evaluator_answers "
                "UNION SELECT submission_token FROM comments"
            )
            keys = cursor.fetchall()
            for offset in range(0, len(keys), 1000):
                cursor.executemany(
                    "INSERT INTO response_rekey (old_key, new_key) VALUES (%s, %s)",
                    [(key, token_hex(32)) for (key,) in keys[offset:offset + 1000]],
                )

            cursor.execute(
                "UPDATE evaluator_response_scores s JOIN response_rekey r ON r.old_key = s.score_link_token "
                "SET s.score_link_token = r.new_key"
            )
            cursor.execute(
                "UPDATE evaluator_answers a JOIN response_rekey r ON r.old_key = a.submission_token "
                "SET a.submission_token = r.new_key"
            )
            cursor.execute(
                "UPDATE comments c JOIN response_rekey r ON r.old_key = c.submission_token "
                "SET c.submission_token = r.new_key"
            )
            conn.commit()

            cursor.execute(
                "ALTER TABLE participation "
                "DROP COLUMN submission_token, DROP COLUMN submitted_at, "
                "DROP COLUMN response_enabled, DROP COLUMN id, DROP PRIMARY KEY, "
                "ADD PRIMARY KEY (user_id, cycle_id, target_id)"
            )
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return True


if __name__ == "__main__":
    if migrate():
        print("Response unlinking completed.")
    else:
        print("Participation is already unlinked.")
