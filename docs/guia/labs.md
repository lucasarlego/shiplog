# Puxar labs da vitrine de agentes

Cada lab da vitrine vira um projeto separado no Shiplog, com post do LinkedIn e artigo do Medium.

## Passo a passo

1. Deixe a vitrine aberta: `make app` ou `make dev`, na pasta da vitrine.
2. No painel do Shiplog, escolha **Puxar lab** e clique em **Puxar** no lab que quiser.
3. No projeto, abra **Artigo do Medium** ou **Post do LinkedIn**, escolha os parâmetros e clique em **Gerar**.
4. Revise, publique e marque como **publicado**, com o link. Com o artigo publicado, o post pode incluir o link dele.

Puxar não gera texto, então não gasta a sua cota do Claude.

## O que vem

O código completo do lab, os problemas que ele resolve, o guia de estudo e os commits. O Claude lê essa cópia, e os
trechos de código do artigo são conferidos nela. Para acrescentar um contexto seu, use as **Notas do projeto**.

- **O lab mudou?** Clique em **Puxar de novo** no projeto. O nome, as notas e os textos já feitos são mantidos.
- **O lab tem repositório público?** Preencha `repository` no `agent.toml` dele e puxe de novo: o texto passa a divulgar
  o link. Sem isso, o Claude é avisado de que o código é privado e não coloca link.

Depois de puxar, a vitrine pode ficar fechada. Se ela roda em outro endereço, defina `SHIPLOG_VITRINE_URL` (o padrão é
`http://127.0.0.1:8000`).

---

[← Voltar ao README](../../README.md)
