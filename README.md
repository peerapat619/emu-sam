# Personal Secretary Chatbot
<img width="1254" height="1254" alt="68e53fee-4ee6-4c2e-a708-b4b0f5d21059" src="https://github.com/user-attachments/assets/fe368fe0-e697-47a1-9e88-4d469ed717bb" />

แชทบอตเลขาสาวส่วนตัวสายจีบแบบ local-first ใช้ free AI agent ผ่าน Ollama เป็นค่าเริ่มต้น และยังสลับไป OpenAI Responses API ได้ถ้าต้องการ

หน้าเว็บออกแบบเป็น 8-bit dating sim UI: ห้อง pixel art, หน้าต่างแชท, ค่าสนิท, ภารกิจ, เหรียญ, action dock และรายการงานล่าสุด

## Free AI Agent

ค่าเริ่มต้นคือโหมดฟรี:

```powershell
$env:ASSISTANT_TIMEZONE="Asia/Bangkok"
$env:ASSISTANT_PROVIDER="free"
$env:OLLAMA_MODEL="qwen2.5:0.5b"
```

ถ้ามี Ollama ในเครื่อง ให้รันโมเดลก่อน:

```powershell
ollama pull qwen2.5:0.5b
ollama run qwen2.5:0.5b
```

ถ้า PowerShell หา `ollama` ไม่เจอ ใช้ path เต็มบน Windows:

```powershell
& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" pull qwen2.5:0.5b
& "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" run qwen2.5:0.5b
```

จากนั้นเปิดแอปด้วย `python server.py`

ถ้ายังไม่ได้ติดตั้ง Ollama แอปจะใช้ local fallback ที่คุยโหมดเลขาสายจีบและทำคำสั่งพื้นฐานได้ แต่คำตอบจะไม่ฉลาดเท่าโมเดลจริง

หรือสร้างไฟล์ `.env` ในโฟลเดอร์โปรเจกต์:

```text
ASSISTANT_PROVIDER=free
OLLAMA_MODEL=qwen2.5:0.5b
OLLAMA_BASE_URL=http://127.0.0.1:11434
ASSISTANT_TIMEZONE=Asia/Bangkok
```

## Optional OpenAI Mode

ถ้าต้องการใช้ OpenAI แทนโหมดฟรี:

```powershell
$env:ASSISTANT_PROVIDER="openai"
$env:OPENAI_API_KEY="ใส่คีย์ของคุณ"
$env:OPENAI_MODEL="gpt-4.1-mini"
```

## Run locally

```powershell
python server.py
```

เปิดเว็บที่:

```text
http://127.0.0.1:8000
```

## Example messages

```text
จีบฉันหน่อย
วันนี้เหนื่อยมาก
เวลาเท่าไหร่ตอนนี้
เพิ่มงาน ซื้อของ พรุ่งนี้ 18:00
เตือน โทรหาลูกค้า วันนี้ 14:30
ดูงานวันนี้
ดูงานทั้งหมด
เสร็จ 1
ลบ 1
ช่วยเหลือ
```

## Troubleshooting

ถ้าใช้ OpenAI แล้วเห็น `HTTP 429` พร้อม `insufficient_quota` แปลว่า API key ถูกอ่านได้แล้ว แต่บัญชีหรือโปรเจกต์ OpenAI ยังไม่มี quota/billing ใช้งานได้ ให้ตรวจ Billing ใน OpenAI Platform, เติมเครดิตหรือตั้ง payment method แล้วลองใหม่อีกครั้ง

ถ้าใช้ free mode แล้วคำตอบขึ้นว่าไม่เจอ Ollama ให้เปิด Ollama หรือ pull โมเดลก่อน:

```powershell
ollama pull qwen2.5:0.5b
ollama run qwen2.5:0.5b
```

ระหว่าง AI backend ไม่พร้อม แอปยังมี local fallback สำหรับคำสั่งพื้นฐาน เช่น ดูเวลา เพิ่มงาน ดูงาน เสร็จ และลบงาน

## Raspberry Pi notes

โปรเจกต์นี้ใช้ Python standard library, SQLite และ local AI ผ่าน Ollama จึงย้ายไปรันบน Raspberry Pi ได้ง่าย ภายหลังสามารถเพิ่ม FastAPI, Docker, systemd service, LINE/Telegram integration หรือ local AI model อื่นได้โดยไม่ต้องเปลี่ยนฐานข้อมูลหลัก

ตอนนี้ server หลักใช้ Python standard library + SQLite จึงไม่ต้องติดตั้ง dependency เพิ่ม หากต้องการเปลี่ยนไปใช้ FastAPI ภายหลัง โครง `app/main.py` เตรียมไว้ให้แล้ว
