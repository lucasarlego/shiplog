"""Spec 011 — tradução de posts e artigos já escritos."""

import json

import pytest
from fastapi.testclient import TestClient

from conftest import POST_OK, wait_job
from shiplog.app import create_app
from shiplog.services import traducao

CODIGO = "```python\n# comentário\nx = 1\n```"
CORPO = f"Veja [o guia](https://ex.com/a).\n\n{CODIGO}\n\n- item:\n\n  ```bash\n  ls\n  ```\n\nFim."
ARTIGO = {"titulo": "Título", "subtitulo": "Sub", "corpo_markdown": CORPO, "tags": ["Python"],
          "trechos_de_codigo": [{"arquivo": "a.py", "linhas": "1-2"}], "sugestoes_de_imagens": ["um diagrama"]}
ARTIGO_EN = {"titulo": "Title", "subtitulo": "Sub", "tags": ["Python"], "sugestoes_de_imagens": ["a diagram"],
             "corpo_markdown": "See [the guide](https://ex.com/a).\n\n[[CODIGO_1]]\n\n- item:\n\n  [[CODIGO_2]]\n\nEnd."}
POST_EN = {"texto": "I built it. https://medium.com/en", "hooks_alternativos": ["a", "b"], "hashtags": ["Python", "#AI"],
           "resumo_tecnico": "App", "destaques": ["Queue"]}


@pytest.fixture
def client(ctx):
    with TestClient(create_app(ctx)) as c:
        yield c


@pytest.fixture
def pid(ctx):
    return ctx.dao.criar_projeto(origem="local", nome="App", caminho_local="/nao/existe")


def artigo(ctx, pid, **extra):
    return ctx.dao.inserir_versao("artigos", {**ARTIGO, "projeto_id": pid, "parametros": {"idioma": "pt"}, **extra})


def post(ctx, pid, texto=POST_OK["post"], **extra):
    campos = {k: POST_OK[k] for k in ("hooks_alternativos", "hashtags", "resumo_tecnico", "destaques")}
    return ctx.dao.inserir_versao("posts", {**campos, "texto": texto, "projeto_id": pid, **extra})


def traduzir(client, ctx, rota, vid, idioma="en"):
    r = client.post(f"/api/{rota}/{vid}/translate", json={"idioma": idioma})
    assert r.status_code == 202, r.text
    return wait_job(ctx, r.json()["id"])


def test_artigo_vira_nova_versao_com_o_codigo_identico(client, ctx, fake_cli, pid):
    vid = artigo(ctx, pid)
    fake_cli.set([{"structured": ARTIGO_EN}])
    g = traduzir(client, ctx, "articles", vid)
    assert g["status"] == "concluido", g
    novo, original = client.get(f"/api/projects/{pid}/articles").json()
    assert original["id"] == vid and original["corpo_markdown"] == CORPO and original["traducao"] == ""
    assert (novo["traducao"], novo["origem_id"], novo["status"], novo["parametros"]["idioma"]) == ("en", vid, "rascunho", "en")
    assert novo["corpo_markdown"] == CORPO.replace("Veja [o guia]", "See [the guide]").replace("Fim.", "End.")
    assert novo["trechos_de_codigo"] == ARTIGO["trechos_de_codigo"]
    call = fake_cli.calls()[0]
    assert "x = 1" not in call["stdin"] and "[[CODIGO_2]]" in call["stdin"] and "inglês" in call["stdin"]
    assert call["argv"][call["argv"].index("--tools") + 1] == ""


def test_resposta_que_perde_codigo_ou_link_e_corrigida(client, ctx, fake_cli, pid):
    vid = artigo(ctx, pid)
    fake_cli.set([{"structured": {**ARTIGO_EN, "corpo_markdown": "See the guide. [[CODIGO_1]]"}}, {"structured": ARTIGO_EN}])
    assert traduzir(client, ctx, "articles", vid)["avisos"] == ["correcao_aplicada"]
    pedido = fake_cli.calls()[1]["stdin"]
    assert "[[CODIGO_1]] deve aparecer" in pedido and "falta o link https://ex.com/a" in pedido
    fake_cli.set([{"structured": {**ARTIGO_EN, "corpo_markdown": "See."}}])
    assert traduzir(client, ctx, "articles", vid)["erro_codigo"] == "schema_invalido"
    assert len(client.get(f"/api/projects/{pid}/articles").json()) == 2


def test_publica_os_dois_e_o_original_manda_no_projeto(client, ctx, fake_cli, pid):
    a = artigo(ctx, pid)
    client.patch(f"/api/articles/{a}/status", json={"status": "publicado", "link": "https://medium.com/pt"})
    fake_cli.set([{"structured": ARTIGO_EN}])
    en = traduzir(client, ctx, "articles", a)["resultado_id"]
    assert client.get(f"/api/projects/{pid}").json()["ultimo_artigo"]["status"] == "publicado"
    r = client.patch(f"/api/articles/{en}/status", json={"status": "publicado", "link": "https://medium.com/en"})
    assert r.status_code == 200, r.text
    assert client.get(f"/api/projects/{pid}").json()["artigo_publicado"]["id"] == a
    assert ctx.dao.publicada("artigos", pid, "en")["id"] == en
    outra = client.post(f"/api/articles/{en}/versions", json={"titulo": "T2", "corpo_markdown": "x"}).json()
    assert outra["traducao"] == "en"  # editar uma tradução continua sendo tradução
    assert client.patch(f"/api/articles/{outra['id']}/status", json={"status": "publicado"}).status_code == 409

    # O post traduzido aponta para o artigo no mesmo idioma.
    p = post(ctx, pid, "Fiz isso. https://medium.com/pt", rodada=1)
    fake_cli.set([{"structured": POST_EN}])
    g = traduzir(client, ctx, "posts", p)
    assert g["status"] == "concluido", g
    assert "https://medium.com/en" in fake_cli.calls()[0]["stdin"] and "medium.com/pt" not in fake_cli.calls()[0]["stdin"]
    novo = client.get(f"/api/projects/{pid}/posts").json()[0]
    assert novo["hashtags"] == ["#Python", "#AI"] and novo["texto"] == POST_EN["texto"]


def test_recusas_e_tentar_de_novo(client, ctx, fake_cli, pid):
    vid = artigo(ctx, pid)
    for idioma, texto in (("pt", "já está nesse idioma"), ("xx", "Idioma inválido")):
        r = client.post(f"/api/articles/{vid}/translate", json={"idioma": idioma})
        assert r.status_code == 422 and texto in r.json()["erro"]["mensagem"]
    assert client.post("/api/posts/999/translate", json={"idioma": "en"}).status_code == 404
    fake_cli.set([{"error": "falhou"}, {"structured": ARTIGO_EN}])
    g = traduzir(client, ctx, "articles", vid, "es")
    assert g["status"] == "erro"
    n = wait_job(ctx, client.post(f"/api/jobs/{g['id']}/retry").json()["id"])
    assert n["status"] == "concluido" and ctx.dao.versao("artigos", n["resultado_id"])["traducao"] == "es"


@pytest.mark.parametrize("texto", ["sem código", CORPO, "~~~\na\n```\nb\n~~~", "````md\n```\nx\n```\n````", "```\n```",
                                   "```py\nnunca fecha", CODIGO + "\n" + CODIGO])
def test_proteger_e_restaurar_devolve_o_mesmo_texto(texto):
    marcado, blocos = traducao.proteger(texto)
    assert traducao.restaurar(marcado, blocos) == texto


def test_codigo_com_barra_invertida_nao_quebra():
    texto = "```py\nre.sub(r'\\1\\g<0>', 'x')\n```"
    marcado, blocos = traducao.proteger(texto)
    assert marcado == "[[CODIGO_1]]" and traducao.restaurar(marcado, blocos) == texto


def test_export_marca_a_traducao(client, ctx, pid):
    artigo(ctx, pid, traducao="en")
    assert "(tradução: en)" in client.get("/api/export?formato=md").text
    assert json.loads(client.get("/api/export?formato=json").text)["projetos"][0]["artigos"][0]["traducao"] == "en"
