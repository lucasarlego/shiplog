"""Labs puxados da vitrine de agentes (spec 010).

A vitrine entrega um pacote por lab: textos, problemas resolvidos, código, guia e histórico. O código vai para a pasta
de dados e a geração lê essa cópia, como faz com um clone. Puxar nunca gera texto, porque isso gasta a cota do Claude:
quem gera é o usuário, na tela, ou o aviso de lab finalizado (api/labs.py).
"""

from __future__ import annotations

import logging
import shutil
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import quote

import httpx
from pydantic import BaseModel, Field, ValidationError

from ..errors import AppError
from ..storage.dao import Dao
from .projects import ProjectService, slug

log = logging.getLogger("shiplog.labs")

TIMEOUT_S = 15
PASTA_EXTRA = "_shiplog"  # o que não é código do lab
GUIA = f"{PASTA_EXTRA}/guia-de-estudo.md"


class TextoTecnica(BaseModel):
    problem: str
    solution: str


class Tecnica(BaseModel):
    name: str
    file: str
    built_in: bool = False
    texts: dict[str, TextoTecnica]


class TextoTecnico(BaseModel):
    title: str
    summary: str


class Textos(BaseModel):
    name: str
    summary: str = ""
    technical: TextoTecnico | None = None


class Framework(BaseModel):
    name: str
    version: str | None = None


class LabResumo(BaseModel):
    """Só os campos usados aqui; a vitrine manda outros, que são ignorados."""

    id: str = Field(min_length=1, max_length=200)
    status: str = ""
    technologies: list[str] = Field(default_factory=list)
    framework: Framework
    texts: dict[str, Textos] = Field(min_length=1)
    techniques: list[Tecnica] = Field(default_factory=list)


class Catalogo(BaseModel):
    agents: list[LabResumo]


class Arquivo(BaseModel):
    path: str = Field(min_length=1)
    content: str


class Commit(BaseModel):
    date: str
    message: str


class Desenvolvimento(BaseModel):
    commits: list[Commit] = Field(default_factory=list)


class Lab(LabResumo):
    repository: str | None = Field(default=None, pattern=r"^https://\S+$")
    model: str = ""
    files: list[Arquivo] = Field(min_length=1)
    guide_text: str = ""
    development: Desenvolvimento = Field(default_factory=Desenvolvimento)


def _pt(textos: dict[str, Any]) -> Any:
    return textos.get("pt") or next(iter(textos.values()))


def nome_de(lab: LabResumo) -> str:
    t = _pt(lab.texts)
    return t.technical.title if t.technical else t.name


def descrever(lab: Lab) -> str:
    """O que a geração precisa saber e que não está nos arquivos."""
    t = _pt(lab.texts)
    partes = [
        "Este é um projeto individual do autor, " + ("já finalizado." if lab.status == "finished" else
                                                    "ainda em desenvolvimento.")
        + " Apresente-o assim: não diga que é um lab, um exercício ou parte de um estudo, nem cite a vitrine."
        " Os dados de exemplo são fictícios: não os apresente como resultado ou cliente real.",
        f"Feito com {lab.framework.name} {lab.framework.version or ''}".rstrip()
        + (f" e o modelo {lab.model}" if lab.model else "") + ".",
        *([t.technical.summary] if t.technical else []),
        f"O agente: {t.name}. {t.summary}".strip(),
    ]
    if lab.techniques:
        itens = [(x, _pt(x.texts)) for x in lab.techniques]
        partes.append("Problemas que o projeto resolve:\n" + "\n".join(
            f"- {p.problem}: {p.solution} (`{x.name}` em {x.file}"
            + (f"; já vem pronto no {lab.framework.name})" if x.built_in else ")") for x, p in itens))
    if lab.technologies:
        partes.append("Tecnologias: " + ", ".join(lab.technologies) + ".")
    if lab.guide_text.strip():
        partes.append(f"Há notas técnicas em `{GUIA}`, com conceitos, tradeoffs e armadilhas. Use-as como apoio, sem citá-las; "
                      "os trechos de código devem vir dos arquivos do projeto.")
    if lab.development.commits:
        partes.append("Commits do projeto:\n" + "\n".join(f"- {c.date[:10]}: {c.message}" for c in lab.development.commits))
    return "\n\n".join(partes)


def _gravar(lab: Lab, destino: Path) -> None:
    """Grava os arquivos em uma pasta nova. Caminho que sai dela é recusado."""
    for a in [*lab.files, *([Arquivo(path=GUIA, content=lab.guide_text)] if lab.guide_text.strip() else [])]:
        rel = PurePosixPath(a.path)
        if rel.is_absolute() or ".." in rel.parts or "\\" in a.path or "\0" in a.path or ".git" in rel.parts:
            raise AppError("lab_invalido", f"O lab tem um caminho de arquivo inválido: {a.path!r}.", None, 422)
        arq = destino / rel
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_text(a.content, encoding="utf-8")


class LabService:
    def __init__(self, dao: Dao, projects: ProjectService, url: str,
                 transport: httpx.BaseTransport | None = None) -> None:
        self.dao = dao
        self.projects = projects
        self.url = url.rstrip("/")
        self.transport = transport

    def _buscar(self, caminho: str, modelo: type[BaseModel]) -> Any:
        try:
            with httpx.Client(timeout=TIMEOUT_S, transport=self.transport, trust_env=False) as c:
                r = c.get(self.url + caminho)
        except httpx.HTTPError as e:
            log.info("Vitrine indisponível: %s", type(e).__name__)
            raise AppError("vitrine_fechada", f"A vitrine de agentes não respondeu em {self.url}.",
                           "Abra a vitrine (make app, na pasta da vitrine) e tente de novo.", 503) from e
        if r.status_code == 404 and modelo is Lab:
            raise AppError("nao_encontrado", "Este lab não está mais na vitrine.", "Atualize a lista de labs.", 404)
        try:
            r.raise_for_status()
            return modelo.model_validate(r.json())
        except (httpx.HTTPStatusError, ValueError) as e:  # ValueError inclui JSON e ValidationError
            campos = [".".join(map(str, x["loc"])) for x in e.errors()][:5] if isinstance(e, ValidationError) else []
            log.warning("Resposta inesperada da vitrine (%s): %s", r.status_code, campos)
            raise AppError("vitrine_incompativel", f"O endereço {self.url} respondeu algo que não é um lab da vitrine.",
                           "Confira se é a vitrine que está nesse endereço e se ela está atualizada.", 502,
                           {"campos": campos}) from e

    def listar(self) -> list[dict[str, Any]]:
        projetos = {p["lab_id"]: p["id"] for p in self.dao.listar_projetos() if p["lab_id"]}
        return [{
            "id": lab.id, "nome": nome_de(lab), "resumo": (t.technical.summary if t.technical else t.summary),
            "framework": lab.framework.name, "finalizado": lab.status == "finished",
            "tecnologias": lab.technologies, "projeto_id": projetos.get(lab.id),
        } for lab in self._buscar("/api/agents", Catalogo).agents for t in [_pt(lab.texts)]]

    def puxar(self, lab_id: str) -> dict[str, Any]:
        """Cria o projeto do lab, ou atualiza o código e o contexto dele. Nome, notas e textos já feitos ficam."""
        lab: Lab = self._buscar(f"/api/agents/{quote(lab_id, safe='')}/package", Lab)
        if lab.id != lab_id:
            raise AppError("lab_invalido", "A vitrine devolveu outro lab.", None, 502)
        nova = self.projects.repos_dir / f".puxando-{slug(lab_id)}"
        shutil.rmtree(nova, ignore_errors=True)
        try:
            nova.mkdir(parents=True)
            _gravar(lab, nova)
            p = self.dao.projeto_por_lab(lab_id)
            if p and self.dao.geracao_ativa_do_projeto(p["id"]):
                raise AppError("validacao", "Há uma geração em andamento neste projeto.",
                               "Espere terminar ou cancele antes de puxar de novo.", 409)
            pid = p["id"] if p else self.dao.criar_projeto(origem="lab", nome=nome_de(lab), lab_id=lab_id)
            destino = self.projects.repos_dir / f"{pid}-{slug(lab_id)}"
            shutil.rmtree(destino, ignore_errors=True)
            nova.replace(destino)
        finally:
            shutil.rmtree(nova, ignore_errors=True)
        self.dao.atualizar_projeto(pid, descricao=descrever(lab), url_repo=lab.repository, caminho_local=str(destino),
                                   arquivado=False)
        log.info("Lab %s puxado para o projeto %s", lab_id, pid)
        return {**self.projects.detalhe(pid), "criado": p is None, "finalizado": lab.status == "finished"}
