"""Rotas dos labs da vitrine de agentes (spec 010)."""

from fastapi import APIRouter, Depends

from ..context import AppContext
from .deps import get_ctx

router = APIRouter(tags=["labs"])


@router.get("/labs")
def listar(ctx: AppContext = Depends(get_ctx)) -> list[dict]:
    return ctx.labs.listar()


@router.post("/labs/{lab_id}/pull")
def puxar(lab_id: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    return ctx.labs.puxar(lab_id)
