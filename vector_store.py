"""All vector DB code for AI-Hangover: store memories as embeddings in Qdrant and search them by meaning."""

import uuid
from datetime import datetime, timezone

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointIdsList, PointStruct, VectorParams
from sentence_transformers import SentenceTransformer

import config

# Embedding model, loaded once when this module is imported. It turns text into 384 numbers.
EMBEDDING_DIM = 384
_model = SentenceTransformer("all-MiniLM-L6-v2")

# Qdrant client: cloud if QDRANT_URL is set in .env, otherwise a local folder inside DATA_DIR.
if config.QDRANT_URL:
    _client = QdrantClient(url=config.QDRANT_URL, api_key=config.QDRANT_API_KEY)
else:
    _client = QdrantClient(path=str(config.DATA_DIR / "qdrant"))

COLLECTION = config.QDRANT_COLLECTION

# Create our collection only if it doesn't exist yet (we never touch any other collection).
# Cosine distance: compares the direction of two vectors, i.e. how similar their meaning is.
if not _client.collection_exists(COLLECTION):
    _client.create_collection(
        collection_name=COLLECTION,
        vectors_config=VectorParams(size=EMBEDDING_DIM, distance=Distance.COSINE),
    )


def embed(text: str) -> list[float]:
    """Turn text into a 384-number vector that captures its meaning."""
    return _model.encode(text).tolist()


def _to_dict(point, score=None) -> dict:
    """Turn a Qdrant point into a plain dict: {id, text, created_at, ...other payload, score?}."""
    result = {"id": str(point.id), **point.payload}
    if score is not None:
        result["score"] = score
    return result


def add_memory(text: str, metadata: dict | None = None) -> str:
    """Store one memory and return its new id."""
    memory_id = str(uuid.uuid4())
    payload = {"text": text, "created_at": datetime.now(timezone.utc).isoformat()}
    payload.update(metadata or {})  # extra info such as {"project": "..."}
    _client.upsert(
        collection_name=COLLECTION,
        points=[PointStruct(id=memory_id, vector=embed(text), payload=payload)],
    )
    return memory_id


def search(query: str, limit: int = 5) -> list[dict]:
    """Find the memories closest in meaning to the query, best match first."""
    response = _client.query_points(
        collection_name=COLLECTION,
        query=embed(query),
        limit=limit,
        with_payload=True,
    )
    return [_to_dict(point, score=point.score) for point in response.points]


def get_all(with_vectors: bool = False) -> list[dict]:
    """Return every stored memory. With with_vectors=True each dict also has its "vector"."""
    memories = []
    offset = None  # scroll pages through the collection; offset says where the next page starts
    while True:
        points, offset = _client.scroll(
            collection_name=COLLECTION,
            limit=100,
            offset=offset,
            with_payload=True,
            with_vectors=with_vectors,
        )
        for point in points:
            memory = _to_dict(point)
            if with_vectors:
                memory["vector"] = point.vector
            memories.append(memory)
        if offset is None:  # no more pages
            break
    return memories


def delete_memories(ids: list[str]) -> None:
    """Delete the memories with these ids."""
    if ids:
        _client.delete(collection_name=COLLECTION, points_selector=PointIdsList(points=ids))


if __name__ == "__main__":
    # Quick manual test: python vector_store.py (cleans up after itself)
    test_ids = [
        add_memory("Ahead uses Postgres as its database."),
        add_memory("The Ahead deadline is December 20."),
        add_memory("Prashanth prefers short explanations."),
    ]
    try:
        print("Search: What database does Ahead use?")
        for hit in search("What database does Ahead use?"):
            if hit["id"] in test_ids:  # only show our test points
                print(f"  {hit['score']:.3f}  {hit['text']}")
    finally:
        delete_memories(test_ids)
        print("Deleted test memories.")
