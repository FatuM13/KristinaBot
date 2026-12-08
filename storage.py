import json
import sqlite3

from dialogue import Candidate


class CandidateStore:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        with self.db:
            self.db.execute("""
                CREATE TABLE IF NOT EXISTS candidates (
                    telegram_id INTEGER PRIMARY KEY,
                    state TEXT NOT NULL,
                    last_message_id INTEGER NOT NULL,
                    pending_replies TEXT NOT NULL
                )
            """)

    def load(self, telegram_id):
        row = self.db.execute(
            "SELECT state, last_message_id, pending_replies FROM candidates WHERE telegram_id = ?",
            (telegram_id,),
        ).fetchone()
        if row is None:
            return Candidate(), 0, []
        saved, last_message_id, pending = row
        state = Candidate.from_json(saved)
        replies = json.loads(pending)
        if state.updating and state.stage == "answers" and json.loads(saved)["stage"] == "complete":
            # A legacy form may have been queued before its answers were checked.
            replies = [
                reply for reply in replies
                if not reply.startswith(("Спасибо, анкета заполнена!", "Анкета на вакансию "))
            ]
        return state, last_message_id, replies

    def save(self, telegram_id, state, message_id, pending):
        with self.db:
            self.db.execute("""
                INSERT INTO candidates (telegram_id, state, last_message_id, pending_replies)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(telegram_id) DO UPDATE SET state = excluded.state,
                    last_message_id = excluded.last_message_id,
                    pending_replies = excluded.pending_replies
            """, (telegram_id, state.to_json(), message_id, json.dumps(pending, ensure_ascii=False)))

    def save_pending(self, telegram_id, pending):
        with self.db:
            self.db.execute("UPDATE candidates SET pending_replies = ? WHERE telegram_id = ?",
                            (json.dumps(pending, ensure_ascii=False), telegram_id))

    def close(self):
        self.db.close()
