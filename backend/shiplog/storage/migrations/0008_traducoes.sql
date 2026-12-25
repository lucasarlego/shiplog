-- 011-traducoes: `traducao` guarda o idioma de destino; vazio = texto original.
ALTER TABLE geracoes ADD COLUMN traducao TEXT NOT NULL DEFAULT '';
ALTER TABLE posts ADD COLUMN traducao TEXT NOT NULL DEFAULT '';
ALTER TABLE artigos ADD COLUMN traducao TEXT NOT NULL DEFAULT '';
-- O original e a tradução podem estar publicados ao mesmo tempo; continua valendo um por idioma e rodada.
DROP INDEX ux_posts_publicado;
DROP INDEX ux_artigos_publicado;
CREATE UNIQUE INDEX ux_posts_publicado ON posts(projeto_id, rodada, traducao) WHERE status = 'publicado';
CREATE UNIQUE INDEX ux_artigos_publicado ON artigos(projeto_id, rodada, traducao) WHERE status = 'publicado';
