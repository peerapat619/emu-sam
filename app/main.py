from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .assistant import Assistant
from .storage import Storage


app = FastAPI(title="Personal Secretary Chatbot")
storage = Storage("assistant.db")
assistant = Assistant(storage)

app.mount("/static", StaticFiles(directory="static"), name="static")


class ChatRequest(BaseModel):
    message: str


@app.on_event("startup")
def startup() -> None:
    storage.init_db()


@app.get("/")
def index() -> FileResponse:
    return FileResponse("static/index.html")


@app.post("/api/chat")
def chat(request: ChatRequest) -> dict:
    reply = assistant.handle(request.message)
    return {"reply": reply}


@app.get("/api/tasks")
def tasks() -> dict:
    return {"tasks": storage.list_tasks()}
