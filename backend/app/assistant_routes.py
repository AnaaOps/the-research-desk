"""Assistant endpoints: ask questions about one of the signed-in user's own reports."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from . import assistant, auth, database
from .jobs import get_job
from .schemas import User

router = APIRouter(prefix="/api/research", tags=["assistant"])


class AskRequest(BaseModel):
    question: str


class AskResponse(BaseModel):
    answer: str
    warning: Optional[str] = None
    available: bool = True


def _dump(obj):
    return obj.model_dump() if hasattr(obj, "model_dump") else obj


def _own_report(job_id: str, user: User):
    """Reports are public market data, but a conversation belongs to the user who opened the report."""
    job = get_job(job_id)
    if not job or not database.user_has_report(user.id, job_id):
        raise HTTPException(404, "Report not found")
    return job


@router.post("/{job_id}/assistant", response_model=AskResponse)
def ask_assistant(job_id: str, body: AskRequest, response: Response, user: User = Depends(auth.current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    job = _own_report(job_id, user)
    if job.stage != "memo_ready":
        raise HTTPException(409, "This report is still being prepared. Try again in a moment.")
    try:
        question = assistant.clean_question(body.question)
    except ValueError as e:
        raise HTTPException(422, str(e))
    if not assistant.allow_request(str(user.id)):
        raise HTTPException(429, "Too many questions. Please wait a minute and try again.")
    earlier = database.assistant_history(user.id, job_id, limit=assistant.MAX_HISTORY_TURNS * 2)
    context = assistant.build_context(job.ticker, job.data, _dump(job.memo), _dump(job.reliability), job.errors)
    result = assistant.ask(question, context, earlier)
    if result["available"]:
        database.add_assistant_exchange(user.id, job_id, question, result["answer"])
    return AskResponse(**result)


@router.get("/{job_id}/assistant")
def assistant_messages(job_id: str, response: Response, user: User = Depends(auth.current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    _own_report(job_id, user)
    return database.assistant_history(user.id, job_id)
