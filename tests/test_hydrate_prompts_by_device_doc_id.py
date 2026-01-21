import sys
import asyncio
import shutil
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database import LocalDB
from src.orchestrator import ChatOrchestrator


def _safe_rmtree(path: Path) -> None:
    def onerror(func, p, exc_info):
        try:
            os.chmod(p, 0o700)
            func(p)
        except Exception:
            pass
    if path.exists():
        shutil.rmtree(path, onerror=onerror)


def test_hydrate_user_context_finds_prompts_when_deviceId_missing():
    async def run():
        test_dir = Path("./test_hydrate_temp")
        _safe_rmtree(test_dir)
        db = LocalDB(str(test_dir))

        orchestrator = ChatOrchestrator(
            gemini_api_key="test_api_key_dummy",
            db_client=db
        )

        chat_id = "5000"
        user_id = "f4d2d3f2-8386-47fe-806b-0c7850368045"
        device_doc_id = "5XoO4rVWLTEIxNmwB7at"

        await db.set("users", user_id, {
            "userId": user_id,
            "chatId": chat_id,
            "status": "active",
            "name": "Alice Smith",
        })

        # Device document intentionally does NOT include "deviceId" field; only doc id exists.
        await db.set("devices", device_doc_id, {
            "userId": user_id,
            "name": "forntcamera",
            "location": "front corridor",
            "status": "registered",
        })

        # Prompts reference deviceId as the device document id.
        await db.set("prompts", "prompt_1", {
            "promptId": "prompt_1",
            "deviceId": device_doc_id,
            "prompt_text": "Notify when the car parked in the pathway is gone",
            "is_active": True,
            "status": "active",
        })

        context = await orchestrator._hydrate_user_context(chat_id, user_data=None)
        assert len(context["devices"]) == 1
        assert context["devices"][0].get("deviceId") == device_doc_id
        assert len(context["active_prompts"]) == 1
        assert context["active_prompts"][0].get("deviceId") == device_doc_id
        assert context["active_prompts"][0].get("deviceName") == "forntcamera"

        _safe_rmtree(test_dir)

    asyncio.run(run())
