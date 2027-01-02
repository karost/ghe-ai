"""System tests against REAL PostgreSQL, Qdrant and Neo4j.

The LLM and embedder are deterministic fakes, so pass/fail shows whether the
pipeline is correct, not how good the model is (see eval_quality.py).

Needs a separate database whose name ends in _test (the tests run the sync
queue, so they must never point at real jobs).

  env: PG_TEST_WORKER_DSN  PG_TEST_APP_DSN  NEO4J_PASSWORD  [QDRANT_KEY]
  run: python -m unittest -v test_system
"""
import hashlib
import json
import os
import unittest
import uuid

import graphrag_improved as base
import graphrag_pg as pg
import sync_worker as worker

COLLECTION = "graphrag_systest"
ENV = {}


class Fake:
    """A paragraph 'A|rel|B' extracts to that triple."""

    fail_vectors = False

    def chat(self, system, user, json_mode=False):
        if not json_mode:
            return "stub answer"
        parts = user.split("|")
        rows = [dict(zip(("source", "relation", "target"), parts))] if len(parts) == 3 else []
        return json.dumps({"graph": rows})

    def embed(self, text):
        raw = hashlib.sha512(text.encode()).digest()
        return [(b - 127.5) / 127.5 for b in raw[: base.VECTOR_SIZE]]


class TestRAG(Fake, pg.PgRAG):
    pass


class TestIndexer(Fake, worker.Indexer):
    def _write_vectors(self, *args):
        if self.fail_vectors:
            raise ConnectionError("injected Qdrant failure")
        super()._write_vectors(*args)


def setUpModule():
    needed = ("PG_TEST_WORKER_DSN", "PG_TEST_APP_DSN", "NEO4J_PASSWORD")
    missing = [n for n in needed if not os.getenv(n)]
    if missing:
        raise unittest.SkipTest(f"missing environment: {missing}")
    import psycopg
    from neo4j import GraphDatabase
    from qdrant_client import QdrantClient

    for role in ("WORKER", "APP"):
        conn = psycopg.connect(os.environ[f"PG_TEST_{role}_DSN"], autocommit=True)
        name = conn.execute("SELECT current_database()").fetchone()[0]
        if not name.endswith("_test"):
            raise RuntimeError(f"refusing to run: database {name!r} is not a test database")
        ENV[role] = pg.PgStore(conn)
    ENV["neo4j"] = GraphDatabase.driver(
        os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687"),
        auth=(os.getenv("NEO4J_USERNAME", "neo4j"), os.environ["NEO4J_PASSWORD"]),
    )
    ENV["qdrant"] = QdrantClient(
        url=os.getenv("QDRANT_URL", "http://127.0.0.1:6333"),
        api_key=os.getenv("QDRANT_KEY"),
    )
    base.COLLECTION, base.VECTOR_SIZE = COLLECTION, 64
    TestIndexer(ENV["WORKER"], ENV["neo4j"], ENV["qdrant"], None, None).setup()


def tearDownModule():
    if "qdrant" in ENV:
        ENV["qdrant"].delete_collection(COLLECTION)
        ENV["neo4j"].close()


class SystemTest(unittest.TestCase):
    def setUp(self):
        self.t = f"systest-{uuid.uuid4().hex[:8]}"
        self.tenants = [self.t]
        self.store = ENV["WORKER"]
        clients = (ENV["neo4j"], ENV["qdrant"], None, None)
        self.indexer = TestIndexer(self.store, *clients)
        self.rag = TestRAG(ENV["APP"], *clients)

    def tearDown(self):
        from qdrant_client import models

        for tenant in self.tenants:
            with ENV["neo4j"].session() as s:
                s.run("MATCH (n) WHERE (n:GRChunk OR n:GREntity) AND n.tenant_id = $t "
                      "DETACH DELETE n", t=tenant).consume()
            ENV["qdrant"].delete(COLLECTION, models.FilterSelector(filter=models.Filter(
                must=[models.FieldCondition(
                    key="tenant_id", match=models.MatchValue(value=tenant))])), wait=True)
            with self.store.tx() as cur:
                for table in ("sync_jobs", "chunks", "document_acl", "documents"):
                    cur.execute(f"DELETE FROM rag.{table} WHERE tenant_id = %s", (tenant,))

    # ---------- helpers ----------
    def drain(self):
        while worker.run_one(self.store, self.indexer):
            pass

    def put(self, doc, text, groups=("staff",), tenant=None, drain=True):
        self.store.submit(tenant or self.t, doc, text, list(groups))
        if drain:
            self.drain()

    def ask(self, groups=("staff",), tenant=None):
        result = self.rag.answer(tenant or self.t, list(groups), "question")
        edges = {(e["source"], e["relation"], e["target"]) for e in result["edges"]}
        return set(result["chunks"].values()), edges

    def release_jobs(self, status=None):
        with self.store.tx() as cur:
            cur.execute("UPDATE rag.sync_jobs SET locked_until = NULL, "
                        "status = COALESCE(%s, status) WHERE tenant_id = %s",
                        (status, self.t))

    def graph_versions(self, doc):
        with ENV["neo4j"].session() as s:
            rows = s.run("MATCH (c:GRChunk {tenant_id: $t, doc_id: $d}) "
                         "RETURN c.version AS v", t=self.t, d=doc)
            return sorted(r["v"] for r in rows)

    def vector_count(self, doc):
        from qdrant_client import models

        return ENV["qdrant"].count(COLLECTION, exact=True, count_filter=models.Filter(must=[
            models.FieldCondition(key="tenant_id", match=models.MatchValue(value=self.t)),
            models.FieldCondition(key="doc_id", match=models.MatchValue(value=doc)),
        ])).count

    # ---------- correctness ----------
    def test_01_publish_and_retrieve(self):
        self.put("d", "Dave|mentors|Bob")
        self.assertEqual(self.ask()[0], {"Dave|mentors|Bob"})

    def test_02_edge_direction(self):
        self.put("d", "Dave|mentors|Bob")
        self.assertEqual(self.ask()[1], {("Dave", "mentors", "Bob")})

    # ---------- access control ----------
    def test_03_wrong_group_sees_nothing(self):
        self.put("d", "A|r|B")
        self.assertEqual(self.ask(("guest",)), (set(), set()))

    def test_04_revoke_is_immediate(self):
        self.put("d", "A|r|B")
        self.store.set_acl(self.t, "d", ["hr"])  # no worker run
        self.assertEqual(self.ask(), (set(), set()))

    def test_05_tenants_are_isolated(self):
        other = self.t + "-b"
        self.tenants.append(other)
        self.put("d", "Alice|knows|Bob")
        self.put("d", "Alice|knows|Secret", tenant=other)
        self.assertEqual(self.ask()[1], {("Alice", "knows", "Bob")})

    def test_06_no_traversal_through_restricted_edge(self):
        self.put("open", "A|r|B")
        self.put("secret", "B|r|C", ("hr",))
        texts, edges = self.ask()
        self.assertEqual(edges, {("A", "r", "B")})
        self.assertNotIn("B|r|C", texts)

    # ---------- update, delete, failure ----------
    def test_07_update_switches_versions(self):
        self.put("d", "A|r|Old")
        self.put("d", "A|r|New", drain=False)
        self.assertEqual(self.ask()[0], {"A|r|Old"})  # old served until published
        self.drain()
        self.assertEqual(self.ask(), ({"A|r|New"}, {("A", "r", "New")}))
        self.assertEqual(self.graph_versions("d"), [2])
        self.assertEqual(self.vector_count("d"), 1)

    def test_08_delete_hides_then_cleans(self):
        self.put("d", "A|r|B")
        self.store.delete(self.t, "d")
        self.assertEqual(self.ask(), (set(), set()))
        self.drain()
        self.assertEqual((self.graph_versions("d"), self.vector_count("d")), ([], 0))

    def test_09_partial_failure_then_retry(self):
        self.put("d", "A|r|Old")
        self.indexer.fail_vectors = True
        self.put("d", "A|r|New")  # graph written, vectors fail
        self.assertEqual(self.ask(), ({"A|r|Old"}, {("A", "r", "Old")}))
        self.indexer.fail_vectors = False
        self.release_jobs()
        self.drain()
        self.assertEqual(self.ask()[0], {"A|r|New"})
        self.assertEqual((self.graph_versions("d"), self.vector_count("d")), ([2], 1))

    def test_10_only_latest_version_is_published(self):
        self.put("d", "A|r|One", drain=False)
        self.put("d", "A|r|Two", drain=False)
        self.drain()
        self.assertEqual(self.ask()[0], {"A|r|Two"})
        self.assertEqual(self.vector_count("d"), 1)

    def test_11_database_permissions(self):
        import psycopg

        self.put("d", "A|r|B")
        app = ENV["APP"]
        with app.tx(self.t + "-other") as cur:
            cur.execute("SELECT count(*) FROM rag.documents WHERE tenant_id = %s", (self.t,))
            self.assertEqual(cur.fetchone()[0], 0)
        for sql in ("SELECT content FROM rag.documents",
                    "DELETE FROM rag.document_acl"):
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                with app.tx(self.t) as cur:
                    cur.execute(sql)

    def test_12_rerun_is_idempotent(self):
        self.put("d", "A|r|B")
        self.release_jobs("pending")
        self.drain()
        self.assertEqual((self.graph_versions("d"), self.vector_count("d")), ([1], 1))

    # ---------- completeness ----------
    def test_13_two_hop_limit_is_known(self):
        self.put("chain", "a|r|b\nb|r|c\nc|r|d\nd|r|e")
        start = pg.chunk_id_for(self.t, "chain", 1, 0)
        found = {(e["source"], e["target"])
                 for e in self.rag.expand(self.t, ["staff"], [start])}
        self.assertEqual(found, {("a", "b"), ("b", "c"), ("c", "d")})  # d->e is cut


if __name__ == "__main__":
    unittest.main()
    