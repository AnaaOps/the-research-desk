"""Assistant endpoints: ask questions about one of the signed-in user's own reports."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from . import assistant, auth, database, jobs

router = APIRouter(prefix="/api/research", tags=["assistant"])


class AskRequest(BaseModel):
    question: str


class AskResponse(BaseModel):
    answer: str
    warning: Optional[str] = None
    available: bool = True


def _dump(obj):
    return obj.model_dump() if hasattr(obj, "model_dump") else obj


def _own_report(job_id: str, user_id: str):
    job = jobs.get_job_for_user(job_id, user_id)        # only the owner can open a report
    if not job:
        raise HTTPException(404, "Report not found")
    return job


@router.post("/{job_id}/assistant", response_model=AskResponse)
def ask_assistant(
    job_id: str,
    body: AskRequest,
    response: Response,
    user=Depends(auth.require_authenticated_csrf),
):
    response.headers["Cache-Control"] = "private, no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"
    job = _own_report(job_id, user.id)
    if job.stage != "memo_ready":
        raise HTTPException(409, "This report is still being prepared. Try again in a moment.")
    try:
        question = assistant.clean_question(body.question)
    except ValueError as e:
        raise HTTPException(422, str(e))
    if not assistant.allow_request(user.id):
        raise HTTPException(429, "Too many questions. Please wait a minute and try again.")
    earlier = database.assistant_history(user.id, job_id, limit=assistant.MAX_HISTORY_TURNS * 2)
    context = assistant.build_context(job.ticker, getattr(job, "data", None), _dump(job.memo),
                                      _dump(job.reliability), job.errors)
    result = assistant.ask(question, context, earlier)
    if result["available"]:
        database.add_assistant_exchange(
            user.id,
            job_id,
            question,
            result["answer"],
        )
    return AskResponse(**result)

@router.get("/{job_id}/assistant")
def assistant_messages(
    job_id: str,
    response: Response,
    user=Depends(auth.get_current_user),
):
    response.headers["Cache-Control"] = "private, no-store, max-age=0"
    response.headers["Pragma"] = "no-cache"

    _own_report(job_id, user.id)
    return database.assistant_history(user.id, job_id)
