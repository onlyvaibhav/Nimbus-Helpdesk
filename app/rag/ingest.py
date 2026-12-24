"""Build the local Chroma collection from company policy files."""

from pathlib import Path
import re

import chromadb

COLLECTION_NAME = "helpdesk_policies"
POLICY_DIR = Path(__file__).resolve().parents[2] / "data" / "policies"
CHROMA_PATH = Path(__file__).resolve().parents[2] / ".chroma"


def split_long_text(text: str, max_words: int = 350, overlap: int = 50) -> list[str]:
    """Split long section text into word chunks with a small overlap."""
    words = text.split()
    if not words:
        return []
    chunks = []
    start = 0
    while start < len(words):
        end = min(start + max_words, len(words))
        chunks.append(" ".join(words[start:end]))
        if end == len(words):
            break
        start = end - overlap
    return chunks


def chunk_document(path: Path) -> list[dict[str, str]]:
    """Split a policy at level-two headings, keeping its title and section."""
    text = path.read_text(encoding="utf-8")
    title = next((line.lstrip("# ").strip() for line in text.splitlines()
                  if line.startswith("# ")), path.stem.replace("_", " ").title())
    sections = re.split(r"(?m)^(## .+)$", text)
    heading = "Introduction"
    body = sections[0].strip()
    chunks = []
    pairs = [(heading, body)]
    pairs.extend((sections[i].lstrip("# ").strip(), sections[i + 1].strip())
                 for i in range(1, len(sections) - 1, 2))
    category = "IT" if path.name.startswith("it_") else "HR"
    for section, content in pairs:
        if not content:
            continue
        for part in split_long_text(content):
            chunks.append({
                "text": f"{title} > {section}\n{part}",
                "source": path.name,
                "section": section,
                "category": category,
            })
    return chunks


def ingest(policy_dir: Path = POLICY_DIR, chroma_path: Path = CHROMA_PATH) -> int:
    """Rebuild the policy collection and return the number of stored chunks."""
    client = chromadb.PersistentClient(path=str(chroma_path))
    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception as exc:
        if "does not exist" not in str(exc).lower():
            raise
    collection = client.create_collection(
        COLLECTION_NAME, metadata={"hnsw:space": "cosine"}
    )
    chunks = [chunk for path in sorted(policy_dir.glob("*.md"))
              for chunk in chunk_document(path)]
    if chunks:
        collection.add(
            ids=[f"policy-{i}" for i in range(len(chunks))],
            documents=[chunk["text"] for chunk in chunks],
            metadatas=[{key: chunk[key] for key in ("source", "section", "category")}
                       for chunk in chunks],
        )
    return len(chunks)


if __name__ == "__main__":
    print(f"Loaded {ingest()} policy chunks.")
