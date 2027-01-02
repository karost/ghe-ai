-- ใช้ครั้งเดียว: psql -v ro_password=... < schema.sql
CREATE TABLE job (
  id         text PRIMARY KEY,
  pack       text NOT NULL,
  fail_count int  NOT NULL DEFAULT 0
);
CREATE TABLE task (
  id       text PRIMARY KEY,
  job_id   text NOT NULL REFERENCES job,
  status   text NOT NULL DEFAULT 'PENDING' CHECK (status IN
           ('PENDING','RUNNING','VERIFYING','WAITING_APPROVAL','DONE','FAILED','ESCALATED')),
  priority int  NOT NULL DEFAULT 0,
  attempt  int  NOT NULL DEFAULT 0
);
CREATE TABLE task_dep (
  task_id    text NOT NULL REFERENCES task,
  depends_on text NOT NULL REFERENCES task,
  PRIMARY KEY (task_id, depends_on)
);
CREATE TABLE trace (               -- เพิ่มได้อย่างเดียว
  id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  task_id text NOT NULL REFERENCES task,
  attempt int  NOT NULL,
  step    text NOT NULL,
  ok      boolean NOT NULL,
  detail  text,
  at      timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE lesson (
  id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  job_id        text NOT NULL REFERENCES job,
  proof_trace   bigint REFERENCES trace,
  pack          text NOT NULL,
  problem       text NOT NULL,
  cause         text,              -- สมมติฐาน จนกว่าจะใช้ซ้ำได้
  fix           text NOT NULL,
  source        text,
  tool_version  text NOT NULL,
  version       int  NOT NULL DEFAULT 1,
  supersedes    bigint REFERENCES lesson,
  success_count int  NOT NULL DEFAULT 0,
  status        text NOT NULL DEFAULT 'candidate' CHECK (status IN
                ('candidate','proven','reused','trusted','suspect','stale')),
  CHECK (status = 'candidate' OR proof_trace IS NOT NULL)
);

CREATE FUNCTION trace_is_append_only() RETURNS trigger LANGUAGE plpgsql AS
$$ BEGIN RAISE EXCEPTION 'trace is append-only'; END $$;
CREATE TRIGGER trace_no_change BEFORE UPDATE OR DELETE ON trace
  FOR EACH ROW EXECUTE FUNCTION trace_is_append_only();

CREATE ROLE agent_ro LOGIN PASSWORD :'ro_password';
GRANT pg_read_all_data TO agent_ro;
