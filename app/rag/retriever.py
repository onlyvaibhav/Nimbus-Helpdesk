"""Search the locally stored policy chunks in ChromaDB."""

from functools import lru_cache
import sys

import chromadb

from app.config import RAG_MAX_DISTANCE, RAG_TOP_K
from app.rag.ingest import CHROMA_PATH, COLLECTION_NAME


@lru_cache(maxsize=1)
def _get_client() -> chromadb.PersistentClient:
    """Reuse one Chroma client across searches."""
    return chromadb.PersistentClient(path=str(CHROMA_PATH))


def search(query: str, k: int = RAG_TOP_K,
           max_distance: float = RAG_MAX_DISTANCE) -> list[dict[str, object]]:
    """Return matching chunks at or below the cosine distance threshold."""
    client = _get_client()
    try:
        collection = client.get_collection(COLLECTION_NAME)
    except Exception as exc:
        if "does not exist" in str(exc).lower():
            return []
        raise
    if collection.count() == 0:
        return []
    results = collection.query(query_texts=[query], n_results=min(k, collection.count()))
    output = []
    for document, metadata, distance in zip(
        results["documents"][0], results["metadatas"][0], results["distances"][0]
    ):
        if distance <= max_distance:
            output.append({
                "text": document,
                "source": metadata["source"],
                "section": metadata["section"],
                "category": metadata["category"],
                "distance": float(distance),
            })
    return output


if __name__ == "__main__":
    query = " ".join(sys.argv[1:]) or "How many sick leave days can I take?"
    matches = search(query)
    if not matches:
        print("No relevant policy documents found.")
    for match in matches:
        print(f"{match['text']}\nSource: {match['source']} ({match['section']}) "
              f"distance={match['distance']:.3f}\n")
