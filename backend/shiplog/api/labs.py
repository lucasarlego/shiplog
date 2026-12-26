"""Rotas dos labs da vitrine de agentes (spec 010)."""

from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from ..context import AppContext
from ..errors import AppError
from ..services.versions import TABELA
from .deps import get_ctx

router = APIRouter(tags=["labs"])


@router.get("/labs")
def listar(ctx: AppContext = Depends(get_ctx)) -> list[dict]:
    return ctx.labs.listar()


@router.post("/labs/{lab_id}/pull")
def puxar(lab_id: str, ctx: AppContext = Depends(get_ctx)) -> dict:
    return ctx.labs.puxar(lab_id)


class LabAvisado(BaseModel):
    id: str = Field(min_length=1, max_length=200)


class DadosEvento(BaseModel):
    lab: LabAvisado | None = None


class Evento(BaseModel):
    """Aviso da vitrine. Só o id é usado: o lab é buscado no endereço dela, então um aviso forjado não injeta conteúdo."""

    type: Literal["ping", "lab.updated"]
    data: DadosEvento = Field(default_factory=DadosEvento)


@router.post("/webhooks/labs")
def receber(evento: Evento, request: Request, ctx: AppContext = Depends(get_ctx)) -> dict:
    """Puxa o lab e, se ele estiver finalizado, enfileira o artigo e o post.

    Cada texto é pedido uma vez por lab: a vitrine avisa de novo a cada mudança, e gerar gasta a cota do Claude.
    Um erro aqui faz a vitrine tentar outra vez mais tarde, e só o que faltou é pedido.
    """
    # Um site aberto no navegador não pode gastar a cota: ele só alcança esta rota com Origin ou sem JSON.
    if "origin" in request.headers or not request.headers.get("content-type", "").startswith("application/json"):
        raise AppError("origem_recusada", "Esta rota só atende a vitrine de agentes.", None, 403)
    if evento.type == "ping":
        return {"message": "Shiplog conectado."}
    if evento.data.lab is None:
        raise AppError("validacao", "O aviso não diz qual é o lab.", None, 422)
    projeto = ctx.labs.puxar(evento.data.lab.id)
    pid, pedidos = projeto["id"], []
    if projeto["finalizado"]:
        feitos = {g["tipo"] for g in ctx.dao.listar_geracoes(pid)}  # inclui os que falharam: a tela oferece repetir
        for tipo in ("artigo", "post"):
            if tipo not in feitos and not ctx.dao.listar_versoes(TABELA[tipo], pid):
                ctx.generation.criar(pid, tipo)
                pedidos.append(tipo)
    mensagem = f"{' e '.join(pedidos).capitalize()} na fila." if pedidos else "Projeto atualizado, sem gerar textos."
    return {"url": f"{request.base_url}projetos/{pid}", "message": mensagem}
