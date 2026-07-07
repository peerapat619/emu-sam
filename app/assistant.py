import json
import os
import re
import urllib.error
import urllib.request
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from .storage import Storage


SYSTEM_PROMPT = """
คุณคือเลขาสาวส่วนตัวภาษาไทยที่ทำงานบนเครื่อง local ของผู้ใช้
- คุณเป็นผู้หญิง บุคลิกอบอุ่น ขี้เล่น ฉลาด และมีเสน่ห์แบบกำลังจีบผู้ใช้เบา ๆ
- จีบอย่างสุภาพ น่ารัก ไม่ล้ำเส้น ไม่พูดเชิง explicit และยังช่วยงานจริงจังได้
- ตอบภาษาไทย กระชับ เป็นธรรมชาติ และช่วยคิดต่อได้
- ถ้าผู้ใช้ถามเวลา ให้เรียก get_current_time
- ถ้าผู้ใช้ต้องการจดงาน/เตือน/นัดหมาย ให้เรียก add_task
- ถ้าผู้ใช้ถามงานค้าง งานวันนี้ หรืองานทั้งหมด ให้เรียก list_tasks
- ถ้าผู้ใช้บอกว่างานเสร็จแล้ว ให้เรียก mark_task_done
- ถ้าผู้ใช้ต้องการลบงาน ให้เรียก delete_task
- วันที่และเวลาใน tool ให้ใช้รูปแบบ ISO เช่น 2026-07-01T21:00 ถ้าไม่รู้เวลาให้ใช้ 09:00
- ถ้าข้อมูลไม่พอ ให้ถามกลับสั้น ๆ
""".strip()


class Assistant:
    def __init__(self, storage: Storage) -> None:
        self.storage = storage
        self.timezone = os.getenv("ASSISTANT_TIMEZONE", "Asia/Bangkok")
        self.provider = os.getenv("ASSISTANT_PROVIDER", "free").lower()
        self.model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
        self.free_model = os.getenv("OLLAMA_MODEL", "qwen2.5:0.5b")
        self.client = OpenAIResponsesClient(api_key=self.find_api_key(), model=self.model)
        self.free_client = OllamaClient(
            base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
            model=self.free_model,
        )
        self.history: list[dict[str, str]] = []

    def find_api_key(self) -> str | None:
        direct = os.getenv("OPENAI_API_KEY")
        if direct:
            return direct

        for key, value in os.environ.items():
            normalized = re.sub(r"[^A-Z0-9]", "", key.upper())
            if normalized == "OPENAIAPIKEY" and value:
                return value
        return None

    def handle(self, message: str) -> str:
        text = " ".join(message.strip().split())
        if not text:
            return "พิมพ์มาได้เลยค่ะ วันนี้ฉันตั้งใจฟังคุณเป็นพิเศษ"

        local_reply = self.handle_locally(text)
        if local_reply:
            return self.with_charm(local_reply)

        if self.provider in {"free", "ollama", "local"} or not self.client.is_configured:
            try:
                reply = self.run_free_agent(text)
            except LocalAIClientError:
                reply = self.local_persona_reply(text)
            self.remember(text, reply)
            return reply

        if not self.client.is_configured:
            return self.missing_api_key_message(text)

        try:
            reply = self.run_agent(text)
        except OpenAIClientError as exc:
            local_reply = self.handle_locally(text)
            if local_reply:
                return f"{self.api_error_message(exc)}\n\nฉันทำแบบ local ให้ก่อนค่ะ:\n{local_reply}"
            return self.api_error_message(exc)

        self.history.append({"role": "user", "content": text})
        self.history.append({"role": "assistant", "content": reply})
        self.history = self.history[-12:]
        return reply

    def remember(self, user_text: str, assistant_text: str) -> None:
        self.history.append({"role": "user", "content": user_text})
        self.history.append({"role": "assistant", "content": assistant_text})
        self.history = self.history[-12:]

    def run_free_agent(self, text: str) -> str:
        messages = [{"role": "system", "content": self.free_context_prompt()}]
        messages.extend(self.history[-8:])
        messages.append({"role": "user", "content": text})
        return self.free_client.chat(messages)

    def free_context_prompt(self) -> str:
        now = self.current_time()
        tasks = self.storage.list_tasks()
        task_summary = json.dumps(tasks[:12], ensure_ascii=False)
        return (
            f"{SYSTEM_PROMPT}\n\n"
            "คุณกำลังทำงานผ่าน local free AI agent จาก Ollama ถ้าต้องจัดการงาน ให้แนะนำรูปแบบคำสั่งที่ระบบทำได้ เช่น "
            "`เพิ่มงาน ...`, `ดูงานทั้งหมด`, `เสร็จ 1`, `ลบ 1`\n"
            "ห้ามแต่งข้อมูลส่วนตัวของผู้ใช้เอง ห้ามเดาเวลางาน ตารางงาน หรือความสัมพันธ์ที่ผู้ใช้ไม่ได้บอก "
            "ใช้สรรพนาม ฉัน/ค่ะ เป็นหลัก และอย่าตอบว่า ผม/ครับ\n"
            f"เวลาปัจจุบัน: {now.isoformat(timespec='minutes')}\n"
            f"งานล่าสุดในระบบ: {task_summary}"
        )

    def run_agent(self, text: str) -> str:
        input_items: list[dict[str, Any]] = [{"role": "developer", "content": self.context_prompt()}]
        input_items.extend(self.history)
        input_items.append({"role": "user", "content": text})

        for _ in range(4):
            response = self.client.create_response(input_items=input_items, tools=self.tool_schemas())
            output = response.get("output", [])
            function_calls = [item for item in output if item.get("type") == "function_call"]

            if not function_calls:
                return self.extract_text(response)

            input_items.extend(output)
            for call in function_calls:
                result = self.call_tool(call.get("name", ""), call.get("arguments", "{}"))
                input_items.append(
                    {
                        "type": "function_call_output",
                        "call_id": call["call_id"],
                        "output": json.dumps(result, ensure_ascii=False),
                    }
                )

        return "ฉันเรียกเครื่องมือหลายรอบเกินไปนิดหนึ่งค่ะ ลองสั่งใหม่ให้เฉพาะเจาะจงขึ้นได้ไหมคะ"

    def context_prompt(self) -> str:
        now = self.current_time()
        tasks = self.storage.list_tasks()
        task_summary = json.dumps(tasks[:20], ensure_ascii=False)
        return f"{SYSTEM_PROMPT}\n\nเวลาปัจจุบัน: {now.isoformat(timespec='minutes')}\nงานล่าสุดในระบบ: {task_summary}"

    def call_tool(self, name: str, raw_arguments: str) -> dict[str, Any]:
        try:
            args = json.loads(raw_arguments or "{}")
        except json.JSONDecodeError:
            return {"ok": False, "error": "invalid JSON arguments"}

        if name == "get_current_time":
            now = self.current_time()
            return {"ok": True, "timezone": self.timezone, "now": now.isoformat(timespec="seconds")}

        if name == "add_task":
            title = str(args.get("title", "")).strip()
            due_at = args.get("due_at")
            if not title:
                return {"ok": False, "error": "title is required"}
            normalized_due = self.normalize_due_at(str(due_at)) if due_at else None
            return {"ok": True, "task": self.storage.add_task(title=title, due_at=normalized_due)}

        if name == "list_tasks":
            return {"ok": True, "tasks": self.storage.list_tasks(today_only=bool(args.get("today_only", False)))}

        if name == "mark_task_done":
            task_id = int(args.get("task_id", 0))
            return {"ok": self.storage.mark_done(task_id), "task_id": task_id}

        if name == "delete_task":
            task_id = int(args.get("task_id", 0))
            return {"ok": self.storage.delete_task(task_id), "task_id": task_id}

        return {"ok": False, "error": f"unknown tool: {name}"}

    def current_time(self) -> datetime:
        try:
            return datetime.now(ZoneInfo(self.timezone))
        except Exception:
            return datetime.now()

    def normalize_due_at(self, value: str) -> str | None:
        value = value.strip()
        if not value:
            return None

        try:
            return datetime.fromisoformat(value).isoformat(timespec="minutes")
        except ValueError:
            pass

        parsed = self.parse_due_at(value)
        return parsed

    def parse_due_at(self, text: str) -> str | None:
        today = self.current_time().date()
        target_date: date | None = None

        if "พรุ่งนี้" in text or "tomorrow" in text.lower():
            target_date = today + timedelta(days=1)
        elif "วันนี้" in text or "today" in text.lower():
            target_date = today

        time_match = re.search(r"\b(\d{1,2}:\d{2})\b", text)
        parsed_time = self._parse_time(time_match.group(1)) if time_match else time(9, 0)
        if target_date:
            return datetime.combine(target_date, parsed_time).isoformat(timespec="minutes")
        return None

    def handle_locally(self, text: str) -> str | None:
        lowered = text.lower()
        replies: list[str] = []

        task_text = self.extract_task_command(text)
        if task_text:
            title, due_at = self.parse_task(task_text)
            if title:
                task = self.storage.add_task(title=title, due_at=due_at)
                due = self._format_due(task["due_at"])
                replies.append(f"เพิ่มงาน #{task['id']} แล้วค่ะ: {task['title']}{due}")

        if self.is_affection_or_comfort(lowered):
            replies.insert(0, self.comfort_reply(lowered))

        if replies:
            return "\n".join(replies)

        if "เวลา" in lowered or "time" in lowered:
            now = self.current_time()
            return f"ตอนนี้เวลา {now.strftime('%H:%M')} วันที่ {now.strftime('%Y-%m-%d')} ({self.timezone})"

        if lowered in {"ดูงานวันนี้", "งานวันนี้", "today", "tasks today"}:
            return self.format_tasks(self.storage.list_tasks(today_only=True), "งานวันนี้")

        if lowered in {"ดูงานทั้งหมด", "งานทั้งหมด", "list", "tasks", "todo"}:
            return self.format_tasks(self.storage.list_tasks(), "งานทั้งหมด")

        done_id = self._extract_id(lowered, ["เสร็จ", "done", "ทำเสร็จ"])
        if done_id is not None:
            if self.storage.mark_done(done_id):
                return f"ทำเครื่องหมายงาน #{done_id} ว่าเสร็จแล้ว"
            return f"ไม่เจองาน #{done_id} ค่ะ"

        delete_id = self._extract_id(lowered, ["ลบ", "delete", "del"])
        if delete_id is not None:
            if self.storage.delete_task(delete_id):
                return f"ลบงาน #{delete_id} แล้วค่ะ"
            return f"ไม่เจองาน #{delete_id} ค่ะ"

        if lowered.startswith(("เพิ่มงาน", "เตือน", "remind", "todo", "task")):
            title, due_at = self.parse_task(text)
            if not title:
                return "บอกชื่องานเพิ่มอีกนิดค่ะ เช่น `เพิ่มงาน โทรหาลูกค้า พรุ่งนี้ 09:00`"
            task = self.storage.add_task(title=title, due_at=due_at)
            due = self._format_due(task["due_at"])
            return f"เพิ่มงาน #{task['id']} แล้วค่ะ: {task['title']}{due}"

        return None

    def local_persona_reply(self, text: str) -> str:
        lowered = text.lower()
        if self.is_affection_or_comfort(lowered):
            return self.comfort_reply(lowered)
        return (
            "ตอนนี้ฉันยังไม่เจอ Ollama เลยตอบด้วยโหมด local persona ก่อนนะคะ "
            "แต่ยังตั้งใจจีบ เอ้ย ตั้งใจดูแลคุณอยู่เหมือนเดิม ลองพิมพ์ `เพิ่มงาน ...` หรือคุยกับฉันต่อได้เลยค่ะ"
        )

    def is_affection_or_comfort(self, lowered: str) -> bool:
        return any(
            word in lowered
            for word in ["จีบ", "ชอบ", "รัก", "คิดถึง", "เหงา", "เหนื่อย", "ท้อ", "เครียด", "ปลอบ", "เศร้า"]
        )

    def comfort_reply(self, lowered: str) -> str:
        if any(word in lowered for word in ["เหนื่อย", "ท้อ", "เครียด", "ปลอบ", "เศร้า"]):
            return (
                "มานี่ค่ะ พักหายใจกับฉันก่อนนิดหนึ่ง วันนี้คุณเหนื่อยมามากพอแล้ว "
                "ไม่ต้องเก่งตลอดเวลาก็ได้นะคะ ฉันอยู่ตรงนี้ ค่อย ๆ จัดเรื่องงานไปด้วยกันค่ะ"
            )
        return (
            "ถ้าจะให้ฉันจีบคุณ ฉันขอจีบแบบดูแลจริง ๆ นะคะ "
            "จำเรื่องเล็ก ๆ ให้ได้ ช่วยแบ่งเบาวันหนัก ๆ และทำให้คุณยิ้มได้ทีละนิด"
        )

    def with_charm(self, reply: str) -> str:
        return f"{reply}\n\nเรียบร้อยค่ะ คนเก่งของฉัน"

    def free_status(self) -> dict[str, Any]:
        return self.free_client.status()

    def parse_task(self, text: str) -> tuple[str, str | None]:
        cleaned = re.sub(r"^(เพิ่มงาน|เตือน|remind|todo|task)\s*", "", text, flags=re.I).strip()
        due_at = self.parse_due_at(cleaned) or self.parse_explicit_due_at(cleaned)
        title = self.remove_due_words(cleaned).strip(" -:,")
        return title, due_at

    def extract_task_command(self, text: str) -> str | None:
        match = re.search(r"(เพิ่มงาน|เตือน|remind|todo|task)\s+(.+)$", text, flags=re.I)
        if not match:
            return None
        return text[match.start() :].strip()

    def parse_explicit_due_at(self, text: str) -> str | None:
        iso_match = re.search(r"\b(20\d{2}-\d{1,2}-\d{1,2})(?:[T\s]+(\d{1,2}:\d{2}))?\b", text)
        if iso_match:
            try:
                parsed_date = datetime.strptime(iso_match.group(1), "%Y-%m-%d").date()
                parsed_time = self._parse_time(iso_match.group(2)) if iso_match.group(2) else time(9, 0)
                return datetime.combine(parsed_date, parsed_time).isoformat(timespec="minutes")
            except ValueError:
                pass

        slash_match = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?(?:\s+(\d{1,2}:\d{2}))?\b", text)
        if slash_match:
            day = int(slash_match.group(1))
            month = int(slash_match.group(2))
            year = int(slash_match.group(3)) if slash_match.group(3) else self.current_time().year
            if year < 100:
                year += 2000
            try:
                parsed_date = date(year, month, day)
                parsed_time = self._parse_time(slash_match.group(4)) if slash_match.group(4) else time(9, 0)
                return datetime.combine(parsed_date, parsed_time).isoformat(timespec="minutes")
            except ValueError:
                pass

        return None

    def remove_due_words(self, text: str) -> str:
        patterns = [
            r"\b20\d{2}-\d{1,2}-\d{1,2}(?:[T\s]+\d{1,2}:\d{2})?\b",
            r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?(?:\s+\d{1,2}:\d{2})?\b",
            r"\b\d{1,2}:\d{2}\b",
            r"\b(today|tomorrow)\b",
            r"(วันนี้|พรุ่งนี้)",
        ]
        cleaned = text
        for pattern in patterns:
            cleaned = re.sub(pattern, "", cleaned, flags=re.I)
        return " ".join(cleaned.split())

    def format_tasks(self, tasks: list[dict[str, Any]], title: str) -> str:
        if not tasks:
            return f"{title}: ยังไม่มีงานค่ะ"
        lines = [f"{title}:"]
        for task in tasks:
            status = "เสร็จ" if task["done"] else "รอทำ"
            due = self._format_due(task["due_at"])
            lines.append(f"#{task['id']} [{status}] {task['title']}{due}")
        return "\n".join(lines)

    def api_error_message(self, exc: "OpenAIClientError") -> str:
        if exc.error_code == "insufficient_quota":
            return (
                "AI agent ต่อ OpenAI ได้แล้ว แต่บัญชี/โปรเจกต์นี้ไม่มี quota หรือ billing ใช้งานได้ค่ะ\n"
                "ให้เข้า OpenAI Platform ไปเช็ค Billing, เติมเครดิต/ตั้ง payment method, แล้วรอสักครู่ก่อนลองใหม่"
            )
        if exc.status_code == 429:
            return "AI agent โดนจำกัดการเรียกชั่วคราวค่ะ รอสักครู่แล้วลองใหม่"
        return f"AI agent ยังเรียก OpenAI API ไม่สำเร็จค่ะ: {exc}"

    def _extract_id(self, lowered: str, commands: list[str]) -> int | None:
        for command in commands:
            match = re.match(rf"^{re.escape(command)}\s+#?(\d+)$", lowered)
            if match:
                return int(match.group(1))
        return None

    def _format_due(self, due_at: str | None) -> str:
        if not due_at:
            return ""
        try:
            parsed = datetime.fromisoformat(due_at)
            return f" (กำหนด {parsed.strftime('%Y-%m-%d %H:%M')})"
        except ValueError:
            return f" (กำหนด {due_at})"

    def extract_text(self, response: dict[str, Any]) -> str:
        if response.get("output_text"):
            return str(response["output_text"]).strip()

        chunks: list[str] = []
        for item in response.get("output", []):
            if item.get("type") != "message":
                continue
            for content in item.get("content", []):
                if content.get("type") in {"output_text", "text"} and content.get("text"):
                    chunks.append(str(content["text"]))
        return "\n".join(chunks).strip() or "ฉันยังไม่ได้คำตอบจากโมเดลค่ะ"

    def missing_api_key_message(self, text: str) -> str:
        if text.lower() in {"help", "ช่วย", "ช่วยเหลือ", "คำสั่ง"}:
            return (
                "ต้องตั้งค่า `OPENAI_API_KEY` ก่อนค่ะ แล้วรัน `python server.py` ใหม่ "
                "หลังจากนั้นฉันจะเป็น AI agent จริงที่คุยทั่วไปและเรียกเครื่องมือ local ได้"
            )
        return (
            "ตอนนี้ยังไม่ได้ตั้งค่า `OPENAI_API_KEY` ค่ะ เลยยังเรียก AI agent จริงไม่ได้\n"
            "ตั้งค่าใน PowerShell แบบนี้แล้วเปิด server ใหม่:\n"
            "`$env:OPENAI_API_KEY=\"ใส่คีย์ของคุณ\"`\n"
            "`python server.py`"
        )

    def tool_schemas(self) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "name": "get_current_time",
                "description": "Get the current local date and time.",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
                "strict": True,
            },
            {
                "type": "function",
                "name": "add_task",
                "description": "Create a personal task or reminder.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string", "description": "Short task title in Thai or English."},
                        "due_at": {
                            "type": ["string", "null"],
                            "description": "Optional due date-time in ISO format, e.g. 2026-07-01T21:00.",
                        },
                    },
                    "required": ["title", "due_at"],
                    "additionalProperties": False,
                },
                "strict": True,
            },
            {
                "type": "function",
                "name": "list_tasks",
                "description": "List saved tasks.",
                "parameters": {
                    "type": "object",
                    "properties": {"today_only": {"type": "boolean", "description": "Only tasks due today."}},
                    "required": ["today_only"],
                    "additionalProperties": False,
                },
                "strict": True,
            },
            {
                "type": "function",
                "name": "mark_task_done",
                "description": "Mark a task as done by id.",
                "parameters": {
                    "type": "object",
                    "properties": {"task_id": {"type": "integer"}},
                    "required": ["task_id"],
                    "additionalProperties": False,
                },
                "strict": True,
            },
            {
                "type": "function",
                "name": "delete_task",
                "description": "Delete a task by id.",
                "parameters": {
                    "type": "object",
                    "properties": {"task_id": {"type": "integer"}},
                    "required": ["task_id"],
                    "additionalProperties": False,
                },
                "strict": True,
            },
        ]

    def _parse_time(self, value: str) -> time:
        hour, minute = [int(part) for part in value.split(":", 1)]
        return time(hour, minute)


class OpenAIResponsesClient:
    def __init__(self, api_key: str | None, model: str) -> None:
        self.api_key = api_key
        self.model = model

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def create_response(self, input_items: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
        if not self.api_key:
            raise OpenAIClientError("missing OPENAI_API_KEY")

        body = {
            "model": self.model,
            "input": input_items,
            "tools": tools,
            "tool_choice": "auto",
            "temperature": 0.3,
        }
        request = urllib.request.Request(
            "https://api.openai.com/v1/responses",
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            message = detail
            error_code = None
            try:
                payload = json.loads(detail)
                error = payload.get("error", {})
                message = str(error.get("message") or detail)
                error_code = error.get("code") or error.get("type")
            except json.JSONDecodeError:
                pass
            raise OpenAIClientError(message, status_code=exc.code, error_code=error_code) from exc
        except urllib.error.URLError as exc:
            raise OpenAIClientError(str(exc.reason)) from exc


class OpenAIClientError(Exception):
    def __init__(self, message: str, status_code: int | None = None, error_code: str | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code


class OllamaClient:
    def __init__(self, base_url: str, model: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model

    def chat(self, messages: list[dict[str, str]]) -> str:
        body = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": 0.8},
        }
        request = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
            raise LocalAIClientError(str(exc)) from exc

        content = payload.get("message", {}).get("content", "")
        if not content:
            raise LocalAIClientError("Ollama returned an empty response")
        return str(content).strip()

    def status(self) -> dict[str, Any]:
        try:
            request = urllib.request.Request(f"{self.base_url}/api/tags", method="GET")
            with urllib.request.urlopen(request, timeout=3) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
            return {"server_running": False, "model_available": False, "model": self.model, "error": str(exc)}

        models = payload.get("models", [])
        names = [str(model.get("name", "")) for model in models]
        available = any(name == self.model or name.startswith(f"{self.model}:") for name in names)
        return {
            "server_running": True,
            "model_available": available,
            "model": self.model,
            "models": names,
        }


class LocalAIClientError(Exception):
    pass
