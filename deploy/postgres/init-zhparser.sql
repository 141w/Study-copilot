-- PostgreSQL 扩展初始化（幂等，由 docker-entrypoint-initdb.d 执行）
--
-- 两个扩展都必须显式 CREATE——基础镜像 pgvector/pgvector:pg16 只是把扩展的
-- .so 放进镜像，不会在新数据库里自动创建。漏掉 vector 会让首次部署直接在
-- schema bootstrap 阶段报 `type "vector" does not exist` 而起不来
-- （2026-11-27 冒烟实测踩到：原脚本只建了 zhparser）。
--
-- 已有数据卷的环境需手工执行一次：
--   docker compose exec db psql -U study_user -d study_copilot -f /path/init-zhparser.sql

-- pgvector：向量检索（messages.embedding / document_chunks.embedding 等 vector(768) 列）
CREATE EXTENSION IF NOT EXISTS vector;

-- zhparser：中文全文检索（PgVectorStore._get_fts_config 探测 pg_ts_config 中名为 'zh' 的配置）
CREATE EXTENSION IF NOT EXISTS zhparser;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_ts_config WHERE cfgname = 'zh') THEN
        CREATE TEXT SEARCH CONFIGURATION zh (PARSER = zhparser);
        -- n=名词 v=动词 a=形容词 i=成语 e=感叹词 l=习用语 j=简称
        ALTER TEXT SEARCH CONFIGURATION zh ADD MAPPING FOR n,v,a,i,e,l,j WITH simple;
        RAISE NOTICE 'zh text search configuration created (zhparser)';
    END IF;
END
$$;
