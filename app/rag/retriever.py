# -*- coding: utf-8 -*-
"""RAG retriever: search ChromaDB (Phase 1)."""
from chromadb import Client


def search(query, k=4, max_distance=0.6):
    """Search ChromaDB for relevant policy chunks.

    Returns a list of dicts with keys:
        text: the chunk content
        source: filename source
        section: section heading
        distance: cosine distance (smaller = more similar)
    """
    client = Client()
    collection = client.get_or_create_collection("helpdesk_policies")

    # Query the collection
    results = collection.query(
        query_texts=[query],
        n_results=k
    )

    # Format results
    output = []
    distances = results.get('distances', [[]])[0] if results.get('distances') else []
    documents = results.get('documents', [[]])[0] if results.get('documents') else []
    metadatas = results.get('metadatas', [[]])[0] if results.get('metadatas') else []

    for i in range(len(documents)):
        if distances[i] is not None and distances[i] <= max_distance:
            output.append({
                "text": documents[i],
                "source": metadatas[i].get("source", "unknown") if metadatas[i] else "unknown",
                "section": metadatas[i].get("section", "unknown") if metadatas[i] else "unknown",
                "distance": distances[i],
            })

    return output


def search_all(query, k=4, max_distance=0.6):
    """Search ChromaDB and include ALL results even if above distance threshold."""
    client = Client()
    collection = client.get_or_create_collection("helpdesk_policies")

    results = collection.query(
        query_texts=[query],
        n_results=k
    )

    output = []
    distances = results.get('distances', [[]])[0] if results.get('distances') else []
    documents = results.get('documents', [[]])[0] if results.get('documents') else []
    metadatas = results.get('metadatas', [[]])[0] if results.get('metadatas') else []

    for i in range(len(documents)):
        if distances[i] is not None:
            output.append({
                "text": documents[i],
                "source": metadatas[i].get("source", "unknown") if metadatas[i] else "unknown",
                "section": metadatas[i].get("section", "unknown") if metadatas[i] else "unknown",
                "distance": distances[i],
            })

    return output


if __name__ == "__main__":
    import sys
    query = sys.argv[1] if len(sys.argv) > 1 else "How many leave days can I carry forward?"
    results = search(query)
    for r in results:
        print(f"Text: {r['text'][:100]}...")
        print(f"Source: {r['source']}, Section: {r['section']}, Distance: {r['distance']:.3f}")
        print()