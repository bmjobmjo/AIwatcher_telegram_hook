import sys
import asyncio
import shutil
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database import LocalDB


def _safe_rmtree(path: Path) -> None:
    def onerror(func, p, exc_info):
        try:
            os.chmod(p, 0o700)
            func(p)
        except Exception:
            pass
    if path.exists():
        shutil.rmtree(path, onerror=onerror)


def test_localdb_enforces_doc_id_matches_id_field():
    async def run():
        test_dir = Path("./test_id_convention_temp")
        _safe_rmtree(test_dir)
        db = LocalDB(str(test_dir))

        user = await db.set("users", "u1", {"userId": "wrong"})
        assert user["_id"] == "u1"
        assert user["userId"] == "u1"

        device = await db.set("devices", "d1", {"deviceId": "wrong"})
        assert device["deviceId"] == "d1"

        prompt = await db.set("prompts", "p1", {"promptId": "wrong"})
        assert prompt["promptId"] == "p1"

        event = await db.set("events", "e1", {"eventId": "wrong"})
        assert event["eventId"] == "e1"

        state = await db.set("user_states", "c1", {"chatId": "wrong"})
        assert state["chatId"] == "c1"

        _safe_rmtree(test_dir)

    asyncio.run(run())
