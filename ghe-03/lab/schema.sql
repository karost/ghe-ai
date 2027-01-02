-- Run as a superuser, once, against an EMPTY database named ragdb.
-- Then set passwords:  \password rag_app   and   \password rag_worker

CREATE ROLE rag_app    LOGIN NOSUPERUSER NOBYPASSRLS;  -- answers questions
CREATE ROLE rag_worker LOGIN NOSUPERUSER NOBYPASSRLS;  -- writes and syncs
REVOKE CONNECT ON DATABASE ragdb FROM PUBLIC;
GRANT CONNECT ON DATABASE ragdb TO rag_app, rag_worker;

CREATE SCHEMA rag;

CREATE TABLE rag.documents (
  tenant_id         text NOT NULL,
  doc_id            text NOT NULL,
  content           text NOT NULL,
  current_version   int  NOT NULL DEFAULT 1,  -- newest requested
  published_version int,                      -- version that may be served
  deleted_at        timestamptz,
  PRIMARY KEY (tenant_id, doc_id)
);

CREATE TABLE rag.chunks (
  tenant_id text NOT NULL,
  chunk_id  uuid NOT NULL,
  doc_id    text NOT NULL,
  version   int  NOT NULL,
  PRIMARY KEY (tenant_id, chunk_id),
  FOREIGN KEY (tenant_id, doc_id) REFERENCES rag.documents
);
CREATE INDEX ON rag.chunks (tenant_id, doc_id, version);

CREATE TABLE rag.document_acl (
  tenant_id text NOT NULL,
  doc_id    text NOT NULL,
  group_id  text NOT NULL,
  PRIMARY KEY (tenant_id, doc_id, group_id),
  FOREIGN KEY (tenant_id, doc_id) REFERENCES rag.documents
);

CREATE TABLE rag.sync_jobs (
  id           bigserial PRIMARY KEY,
  tenant_id    text NOT NULL,
  doc_id       text NOT NULL,
  version      int  NOT NULL,
  status       text NOT NULL DEFAULT 'pending'
               CHECK (status IN ('pending','running','done','failed')),
  attempts     int  NOT NULL DEFAULT 0,
  locked_until timestamptz,
  last_error   text
);
CREATE INDEX ON rag.sync_jobs (id) WHERE status IN ('pending','running');

CREATE TABLE rag.query_audit (
  at        timestamptz NOT NULL DEFAULT now(),
  tenant_id text NOT NULL,
  groups    text[] NOT NULL,
  chunk_ids uuid[] NOT NULL
);

GRANT USAGE ON SCHEMA rag TO rag_app, rag_worker;
GRANT SELECT, INSERT, UPDATE, DELETE
  ON rag.documents, rag.chunks, rag.document_acl, rag.sync_jobs TO rag_worker;
GRANT USAGE ON SEQUENCE rag.sync_jobs_id_seq TO rag_worker;
-- The query role cannot read document content or change anything but the audit.
GRANT SELECT (tenant_id, doc_id, published_version, deleted_at)
  ON rag.documents TO rag_app;
GRANT SELECT ON rag.chunks, rag.document_acl TO rag_app;
GRANT INSERT ON rag.query_audit TO rag_app;

ALTER TABLE rag.documents    ENABLE ROW LEVEL SECURITY;
ALTER TABLE rag.chunks       ENABLE ROW LEVEL SECURITY;
ALTER TABLE rag.document_acl ENABLE ROW LEVEL SECURITY;
ALTER TABLE rag.sync_jobs    ENABLE ROW LEVEL SECURITY;
ALTER TABLE rag.query_audit  ENABLE ROW LEVEL SECURITY;

CREATE POLICY app_tenant ON rag.documents FOR SELECT TO rag_app
  USING (tenant_id = current_setting('app.tenant_id', true));
CREATE POLICY app_tenant ON rag.chunks FOR SELECT TO rag_app
  USING (tenant_id = current_setting('app.tenant_id', true));
CREATE POLICY app_tenant ON rag.document_acl FOR SELECT TO rag_app
  USING (tenant_id = current_setting('app.tenant_id', true));
CREATE POLICY app_tenant ON rag.query_audit FOR INSERT TO rag_app
  WITH CHECK (tenant_id = current_setting('app.tenant_id', true));

CREATE POLICY worker_all ON rag.documents    TO rag_worker USING (true) WITH CHECK (true);
CREATE POLICY worker_all ON rag.chunks       TO rag_worker USING (true) WITH CHECK (true);
CREATE POLICY worker_all ON rag.document_acl TO rag_worker USING (true) WITH CHECK (true);
CREATE POLICY worker_all ON rag.sync_jobs    TO rag_worker USING (true) WITH CHECK (true);