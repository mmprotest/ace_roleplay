"""FastAPI application exposing chat and playbook management."""

from __future__ import annotations

from typing import List, Optional

from fastapi import Depends, FastAPI
from pydantic import BaseModel

from .config import Settings, get_settings
from .curator import Curator
from .db import PlaybookStore
from .pipeline import ChatSession
from .schema import AppliedChange, Bullet, Delta, Section

app = FastAPI(title="ACE Roleplay API")


def get_store(settings: Settings = Depends(get_settings)) -> PlaybookStore:
    return PlaybookStore(settings.db_path)


def get_session(store: PlaybookStore = Depends(get_store), settings: Settings = Depends(get_settings)) -> ChatSession:
    return ChatSession(store=store, settings=settings)


class ChatRequest(BaseModel):
    user_message: str
    session_id: Optional[str] = None
    phase: Optional[str] = None
    emotion: Optional[str] = None
    model: Optional[str] = None


class ChatResponse(BaseModel):
    assistant: str
    applied_changes: List[AppliedChange]


@app.get("/healthz")
async def healthz() -> dict:
    return {"status": "ok"}


@app.get("/playbook", response_model=List[Bullet])
async def list_playbook(section: Optional[Section] = None, store: PlaybookStore = Depends(get_store)) -> List[Bullet]:
    return store.list_bullets(section=section)


class PlaybookMutation(BaseModel):
    delta: Delta


@app.post("/playbook", response_model=AppliedChange)
async def mutate_playbook(payload: PlaybookMutation, store: PlaybookStore = Depends(get_store), settings: Settings = Depends(get_settings)) -> AppliedChange:
    curator = Curator(store, settings)
    result = curator.merge([payload.delta])
    return result[0]


@app.post("/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest, session: ChatSession = Depends(get_session)) -> ChatResponse:
    result = session.chat_turn(payload.user_message, phase=payload.phase, emotion=payload.emotion, model=payload.model)
    return ChatResponse(assistant=result["assistant"], applied_changes=result["applied_changes"])
