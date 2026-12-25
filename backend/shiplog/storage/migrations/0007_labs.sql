-- 010-labs: projetos puxados da vitrine de agentes. `lab_id` evita duplicar quando o mesmo lab é puxado de novo.
CREATE TABLE projetos_novo (
  id INTEGER PRIMARY KEY,
  origem TEXT NOT NULL DEFAULT 'repo' CHECK (origem IN ('repo','livre','local','lab')),
  nome TEXT NOT NULL,
  descricao TEXT NOT NULL DEFAULT '',
  url_repo TEXT,
  url_normalizada TEXT UNIQUE,
  branch TEXT,
  caminho_local TEXT,
  notas TEXT NOT NULL DEFAULT '',
  arquivado INTEGER NOT NULL DEFAULT 0,
  commit_remoto TEXT,
  verificado_em TEXT,
  criado_em TEXT NOT NULL,
  ultima_analise_em TEXT,
  lab_id TEXT UNIQUE
);

INSERT INTO projetos_novo (id, origem, nome, descricao, url_repo, url_normalizada, branch, caminho_local, notas,
                           arquivado, commit_remoto, verificado_em, criado_em, ultima_analise_em)
SELECT id, origem, nome, descricao, url_repo, url_normalizada, branch, caminho_local, notas,
       arquivado, commit_remoto, verificado_em, criado_em, ultima_analise_em
FROM projetos;

DROP TABLE projetos;
ALTER TABLE projetos_novo RENAME TO projetos;
CREATE INDEX ix_projetos_origem ON projetos(origem);
CREATE UNIQUE INDEX ux_projetos_local ON projetos(caminho_local) WHERE origem = 'local';
