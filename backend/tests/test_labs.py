"""Spec 010 — labs puxados da vitrine de agentes."""

import copy
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from conftest import POST_OK, wait_job
from shiplog.app import create_app

LAB = {
    "id": "langchain-05", "status": "finished", "technologies": ["Middleware"], "model": "gemini", "repository": None,
    "framework": {"id": "langchain", "name": "LangChain", "version": "1.7.1"}, "campo_novo": 1,
    "texts": {"pt": {"name": "Assistente", "summary": "Consulta usuários.",
                     "technical": {"title": "Middleware no LangChain", "summary": "Regras em volta do agente."}},
              "en": {"name": "Assistant", "summary": "Looks up users.", "technical": None}},
    "techniques": [{"name": "admin_only", "file": "agent/permission.py", "code": "x", "built_in": False,
                    "texts": {"pt": {"problem": "Exclusão indevida", "solution": "Confere o perfil."}}}],
    "files": [{"path": "README.md", "content": "# Lab de middleware\n"},
              {"path": "agent/permission.py", "content": "def admin_only():\n    return True\n"}],
    "guide_text": "# 05 · Middleware\n\nTradeoffs",
    "development": {"commits": [{"hash": "a1", "date": "2026-12-24T10:00:00-03:00", "message": "Add lab"}]},
}
ARTIGO = {
    "titulo": "Permissão em agentes", "subtitulo": "Com middleware", "corpo_markdown": "# Texto\n\n" + "conteúdo " * 60,
    "tags": ["Python", "LangChain"], "sugestoes_de_imagens": [],
    "trechos_de_codigo": [{"arquivo": "agent/permission.py", "linhas": "1-2", "conteudo": "def admin_only():"}],
}


class Vitrine(httpx.MockTransport):
    def __init__(self):
        self.lab, self.falha = copy.deepcopy(LAB), None
        super().__init__(self.responder)

    def responder(self, req):
        if self.falha:
            raise self.falha
        if req.url.path == "/api/agents":
            return httpx.Response(200, json={"agents": [self.lab], "warnings": []})
        if req.url.path == f"/api/agents/{self.lab['id']}/package":
            return httpx.Response(200, json=self.lab)
        return httpx.Response(404, json={"detail": "agent_not_found"})


@pytest.fixture
def vitrine(ctx):
    ctx.labs.transport = Vitrine()
    return ctx.labs.transport


@pytest.fixture
def client(ctx, vitrine):
    with TestClient(create_app(ctx)) as c:
        yield c


def puxar(client, esperado=200):
    r = client.post("/api/labs/langchain-05/pull")
    assert r.status_code == esperado, r.text
    return r.json()


def test_lista_e_puxa_sem_gerar(client, fake_cli):
    lab = client.get("/api/labs").json()[0]
    assert (lab["nome"], lab["finalizado"], lab["projeto_id"]) == ("Middleware no LangChain", True, None)
    p = puxar(client)
    assert p["origem"] == "lab" and p["criado"] and p["nome"] == "Middleware no LangChain" and p["job_ativo"] is None
    raiz = Path(p["caminho_local"])
    assert (raiz / "agent/permission.py").read_text().startswith("def admin_only")
    assert "Tradeoffs" in (raiz / "_shiplog/guia-de-estudo.md").read_text()
    assert client.get("/api/labs").json()[0]["projeto_id"] == p["id"]
    assert fake_cli.calls() == []


def test_gera_post_com_o_contexto_do_lab(client, ctx, fake_cli):
    p = puxar(client)
    g = wait_job(ctx, client.post(f"/api/projects/{p['id']}/generations", json={"tipo": "post"}).json()["id"])
    assert g["status"] == "concluido", g
    call = fake_cli.calls()[0]
    assert call["cwd"] == p["caminho_local"]
    for trecho in ("Exclusão indevida: Confere o perfil. (`admin_only` em agent/permission.py)", "LangChain 1.7.1",
                   "2026-12-24: Add lab", "_shiplog/guia-de-estudo.md", "privado: não coloque link", "Lab de middleware"):
        assert trecho in call["stdin"], trecho
    assert "Branch:" not in call["stdin"]


def test_gera_artigo_e_confere_os_trechos(client, ctx, fake_cli, vitrine):
    vitrine.lab["repository"] = "https://github.com/x/lab"
    p = puxar(client)
    fake_cli.set([{"structured": ARTIGO}])
    g = wait_job(ctx, client.post(f"/api/projects/{p['id']}/generations", json={"tipo": "artigo"}).json()["id"])
    assert g["status"] == "concluido", g
    assert "https://github.com/x/lab (público" in fake_cli.calls()[0]["stdin"]
    inventado = {**ARTIGO, "trechos_de_codigo": [{"arquivo": "nao/existe.py", "linhas": "1-2", "conteudo": "x"}]}
    fake_cli.set([{"structured": inventado}])
    g = wait_job(ctx, client.post(f"/api/projects/{p['id']}/generations", json={"tipo": "artigo"}).json()["id"])
    assert g["erro_codigo"] == "schema_invalido"


def test_puxar_de_novo_atualiza_e_preserva_o_que_e_do_usuario(client, vitrine):
    p = puxar(client)
    client.patch(f"/api/projects/{p['id']}", json={"nome": "Meu nome", "notas": "Minha nota"})
    vitrine.lab["files"] = [{"path": "novo.py", "content": "x = 1\n"}]
    vitrine.lab["status"] = "in development"
    n = puxar(client)
    assert (n["id"], n["criado"], n["nome"], n["notas"]) == (p["id"], False, "Meu nome", "Minha nota")
    assert "em desenvolvimento" in n["descricao"]
    raiz = Path(n["caminho_local"])
    assert (raiz / "novo.py").exists() and not (raiz / "README.md").exists()


def test_excluir_apaga_a_copia_e_arquivado_volta(client):
    p = puxar(client)
    client.delete(f"/api/projects/{p['id']}?manter_historico=true")
    assert not Path(p["caminho_local"]).exists() and client.get("/api/projects").json() == []
    assert puxar(client)["id"] == p["id"] and len(client.get("/api/projects").json()) == 1
    client.delete(f"/api/projects/{p['id']}")
    assert puxar(client)["criado"]


@pytest.mark.parametrize("caminho", ["../fora.py", "/etc/fora", "a/../../fora", ".git/hooks/x"])
def test_recusa_caminho_fora_da_pasta(client, ctx, vitrine, caminho):
    vitrine.lab["files"].append({"path": caminho, "content": "x"})
    assert puxar(client, 422)["erro"]["codigo"] == "lab_invalido"
    assert client.get("/api/projects").json() == [] and list(ctx.paths.repos.iterdir()) == []


def test_erros_da_vitrine(client, vitrine):
    vitrine.falha = httpx.ConnectError("fechada")
    r = client.get("/api/labs")
    assert r.status_code == 503 and "make app" in r.json()["erro"]["acao_sugerida"]
    vitrine.falha = None
    assert client.post("/api/labs/outro/pull").status_code == 404
    del vitrine.lab["framework"]
    assert puxar(client, 502)["erro"]["codigo"] == "vitrine_incompativel"


def test_geracao_sem_os_arquivos_orienta(client, ctx):
    import shutil

    p = puxar(client)
    shutil.rmtree(p["caminho_local"])
    g = wait_job(ctx, client.post(f"/api/projects/{p['id']}/generations", json={"tipo": "post"}).json()["id"])
    assert g["erro_codigo"] == "lab_sem_arquivos"


def test_contexto_do_mcp_pelo_id(client):
    p = puxar(client)
    c = client.post("/api/context/artigo", json={"projeto_id": p["id"]}).json()
    assert "Exclusão indevida" in c["instrucoes"] and c["material"]["caminho"] == p["caminho_local"]


def avisar(client, tipo="lab.updated", esperado=200, **kw):
    dados = {"lab": {"id": "langchain-05", "files": "ignorado"}} if tipo == "lab.updated" else {}
    r = client.post("/api/webhooks/labs", json={"id": "evt_1", "type": tipo, "data": dados}, **kw)
    assert r.status_code == esperado, r.text
    return r.json()


def test_lab_finalizado_gera_artigo_e_post_uma_vez(client, ctx, fake_cli, vitrine):
    fake_cli.set([{"structured": ARTIGO}, {"structured": POST_OK}])
    r = avisar(client)
    assert r["message"] == "Artigo e post na fila."
    pid = int(r["url"].rsplit("/", 1)[1])
    assert r["url"] == f"http://testserver/projetos/{pid}"
    geracoes = [wait_job(ctx, g["id"]) for g in ctx.dao.listar_geracoes(pid)]
    assert sorted((g["tipo"], g["status"]) for g in geracoes) == [("artigo", "concluido"), ("post", "concluido")]
    vitrine.lab["repository"] = "https://github.com/x/projeto"
    assert avisar(client)["message"] == "Projeto atualizado, sem gerar textos."
    assert len(ctx.dao.listar_geracoes(pid)) == 2 and ctx.dao.projeto(pid)["url_repo"] == "https://github.com/x/projeto"


def test_lab_em_andamento_e_ping_nao_geram(client, ctx, vitrine):
    assert avisar(client, "ping") == {"message": "Shiplog conectado."}
    assert client.get("/api/projects").json() == []
    vitrine.lab["status"] = "in development"
    pid = int(avisar(client)["url"].rsplit("/", 1)[1])
    assert ctx.dao.listar_geracoes(pid) == []


def test_sem_claude_o_aviso_falha_e_a_nova_tentativa_gera(client, ctx, monkeypatch):
    saude = ctx.generation.health
    monkeypatch.setattr(ctx.generation, "health", lambda: {**saude(), "pode_gerar_post": False})
    assert avisar(client, esperado=409)["erro"]["codigo"] == "cli_indisponivel"
    monkeypatch.setattr(ctx.generation, "health", saude)
    assert avisar(client)["message"] == "Artigo e post na fila."


def test_aviso_recusa_paginas_do_navegador(client):
    avisar(client, esperado=403, headers={"origin": "https://malicioso.example"})
    corpo = '{"type": "ping"}'
    assert client.post("/api/webhooks/labs", content=corpo, headers={"content-type": "text/plain"}).status_code in (403, 422)


def test_o_texto_apresenta_um_projeto_individual(client):
    descricao = puxar(client)["descricao"]
    assert "projeto individual" in descricao and "não diga que é um lab" in descricao
    assert "guia de estudo" not in descricao
