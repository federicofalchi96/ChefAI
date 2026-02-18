from pydantic import BaseModel

class ChatRequest(BaseModel):
    message: str
    user_id: str | None = None
    session_id: str | None = None

class ResumeRequest(BaseModel):
    approved: bool
    feedback: str | None = None

    