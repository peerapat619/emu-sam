from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.assistant import Assistant, OpenAIClientError
from app.storage import Storage


class FakeClient:
    is_configured = True

    def __init__(self) -> None:
        self.calls = 0

    def create_response(self, input_items, tools):
        self.calls += 1
        if self.calls == 1:
            return {
                "output": [
                    {
                        "type": "function_call",
                        "call_id": "call_1",
                        "name": "get_current_time",
                        "arguments": "{}",
                    }
                ]
            }
        return {"output_text": "ตอนนี้เป็นเวลาทดสอบค่ะ"}


class QuotaClient:
    is_configured = True

    def create_response(self, input_items, tools):
        raise OpenAIClientError("quota exceeded", status_code=429, error_code="insufficient_quota")


def main() -> None:
    db_path = Path(tempfile.gettempdir()) / "assistant_agent_smoke.db"
    db_path.unlink(missing_ok=True)

    storage = Storage(str(db_path))
    storage.init_db()
    assistant = Assistant(storage)

    local_reply = assistant.handle("เวลาเท่าไหร่ตอนนี้")
    assert "ตอนนี้เวลา" in local_reply

    mixed_reply = assistant.handle("จีบฉันหน่อย แบบสุภาพ วันนี้เหนื่อยมาก ปลอบหน่อย เพิ่มงาน ซื้อกาแฟ พรุ่งนี้ 09:00")
    assert "เพิ่มงาน" in mixed_reply
    assert "ซื้อกาแฟ" in mixed_reply
    assert "09:00" in mixed_reply
    assert storage.list_tasks()[0]["title"] == "ซื้อกาแฟ"

    assistant.provider = "openai"
    assistant.client = FakeClient()

    reply = assistant.handle("ถามโมเดลทดสอบ")
    assert reply == "ตอนนี้เป็นเวลาทดสอบค่ะ"

    assistant.client = QuotaClient()
    fallback_reply = assistant.handle("คุยกับฉันหน่อย")
    assert "ไม่มี quota" in fallback_reply

    db_path.unlink(missing_ok=True)
    print("agent smoke ok")


if __name__ == "__main__":
    main()
