"""Run graphrag_improved.py against local llama-server instances (no OpenAI).

Keep both files in one folder. Needs:
  chat llama-server        http://127.0.0.1:8080/v1
  embedding llama-server   http://127.0.0.1:8081/v1   (--embeddings)
  Qdrant                   http://127.0.0.1:6333
  Neo4j                    bolt://127.0.0.1:7687

Install: pip install qdrant-client neo4j openai
Env:     NEO4J_PASSWORD (required), QDRANT_KEY (if Qdrant uses one),
         LLAMA_API_KEY (if llama-server was started with --api-key)
"""
from __future__ import annotations

import hashlib
import os

import graphrag_improved as base

CHAT_URL = os.getenv("CHAT_BASE_URL", "http://127.0.0.1:8080/v1")
EMBED_URL = os.getenv("EMBED_BASE_URL", "http://127.0.0.1:8081/v1")
CHAT_MODEL = os.getenv("CHAT_MODEL", "qwen3.5-4b")
EMBED_MODEL = os.getenv("EMBED_MODEL", "bge-m3")

TRIPLE_SCHEMA = {
    "type": "object",
    "properties": {
        "graph": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "source": {"type": "string"},
                    "relation": {"type": "string"},
                    "target": {"type": "string"},
                },
                "required": ["source", "relation", "target"],
            },
        }
    },
    "required": ["graph"],
}


class LocalGraphRAG(base.GraphRAG):
    def __init__(self, neo4j_driver, qdrant_client, chat_client, embed_client):
        super().__init__(neo4j_driver, qdrant_client, chat_client)
        self.embedder = embed_client
        self.chat_model = CHAT_MODEL
        self.embed_model = EMBED_MODEL

    def embed(self, text: str) -> list[float]:
        response = self.embedder.embeddings.create(input=text, model=self.embed_model)
        return response.data[0].embedding

    def chat(self, system: str, user: str, json_mode: bool = False) -> str:
        request = {
            "model": self.chat_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0,
            "max_tokens": 2048,
            # Qwen thinking off: faster, and no tokens spent before the JSON.
            "extra_body": {"chat_template_kwargs": {"enable_thinking": False}},
        }
        if json_mode:
            request["response_format"] = {"type": "json_object", "schema": TRIPLE_SCHEMA}
        choice = self.llm.chat.completions.create(**request).choices[0]
        if choice.finish_reason == "length":
            raise RuntimeError("output cut off: shorten the paragraph or raise max_tokens")
        if not choice.message.content:
            raise RuntimeError("LLM returned no content")
        return choice.message.content


def use_matching_collection(rag: LocalGraphRAG) -> None:
    """One collection per embedding model and vector size."""
    size = len(rag.embed("ทดสอบ"))
    tag = hashlib.sha256(rag.embed_model.encode()).hexdigest()[:8]
    base.VECTOR_SIZE = size
    base.COLLECTION = f"graphrag_local_{size}_{tag}"
    print(f"embedding size {size}, collection {base.COLLECTION}")


def main() -> None:
    from neo4j import GraphDatabase
    from openai import OpenAI
    from qdrant_client import QdrantClient

    key = os.getenv("LLAMA_API_KEY", "not-needed")
    driver = GraphDatabase.driver(
        os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687"),
        auth=(os.getenv("NEO4J_USERNAME", "neo4j"), os.environ["NEO4J_PASSWORD"]),
    )
    rag = LocalGraphRAG(
        driver,
        QdrantClient(
            url=os.getenv("QDRANT_URL", "http://127.0.0.1:6333"),
            api_key=os.getenv("QDRANT_KEY"),
        ),
        OpenAI(base_url=CHAT_URL, api_key=key, timeout=600),
        OpenAI(base_url=EMBED_URL, api_key=key, timeout=600),
    )
    sample = (
        "สมชายเป็นพี่เลี้ยงของวิภา\n"
        "โครงการอัลฟาต้องพึ่งความเชี่ยวชาญของวิภา\n"
        "โครงการอัลฟาบริหารจากสำนักงานเชียงใหม่"
    )
    ready = False
    try:
        use_matching_collection(rag)
        rag.setup()
        ready = True
        print("chunks:", rag.ingest("demo-local", "team-notes", sample, ["staff"]))
        result = rag.answer("demo-local", ["staff"], "วิภาเกี่ยวข้องกับเชียงใหม่อย่างไร")
        print(base.format_edges(result["edges"]))
        print(result["answer"])
    finally:
        try:
            if ready:
                rag.delete_document("demo-local", "team-notes")
        finally:
            driver.close()


if __name__ == "__main__":
    main()