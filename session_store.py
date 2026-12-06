import json
import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

from domain.person import Person, StoryProgress

SessionKey = tuple[int, int]


@dataclass
class Session:
    person: Person
    menu_message_id: Optional[int]


class SessionStore:
    """Keep one game and its active keyboard per (chat_id, user_id)."""

    def __init__(self, path: Path):
        self._db = sqlite3.connect(path)
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS game_sessions (
                chat_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                person_json TEXT NOT NULL,
                menu_message_id INTEGER,
                PRIMARY KEY (chat_id, user_id)
            )
        """)

    def close(self) -> None:
        self._db.close()

    def get(self, key: SessionKey) -> Optional[Session]:
        row = self._db.execute(
            "SELECT person_json, menu_message_id FROM game_sessions WHERE chat_id = ? AND user_id = ?",
            key,
        ).fetchone()
        if row is None:
            return None

        data = json.loads(row[0])
        data["inventory"] = set(data["inventory"])
        data["story"] = StoryProgress(**data.get("story", {}))
        return Session(Person(**data), row[1])

    def save(self, key: SessionKey, person: Person, menu_message_id: Optional[int] = None) -> None:
        data = {
            "name": person.name,
            "gender": person.gender,
            "inventory": sorted(person.inventory),
            "health": person.health,
            "goal": person.goal,
            "location": person.location,
            "story": asdict(person.story),
        }
        with self._db:
            self._db.execute("""
                INSERT INTO game_sessions (chat_id, user_id, person_json, menu_message_id)
                VALUES (?, ?, ?, ?)
                ON CONFLICT (chat_id, user_id) DO UPDATE SET
                    person_json = excluded.person_json,
                    menu_message_id = excluded.menu_message_id
            """, (*key, json.dumps(data, ensure_ascii=False), menu_message_id))
