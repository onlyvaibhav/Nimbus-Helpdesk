# -*- coding: utf-8 -*-
"""RAG ingestion: chunk policies and load into ChromaDB (Phase 1)."""
import os
import re
from pathlib import Path
from chromadb import Client
from chromadb.utils import embedding_functions

def chunk_by_heading(text):
    """Split text by ## headings with 50-word overlap"""
    # Split by heading (## Title)
    parts = re.split(r'(##\s*.+?$)', text, flags=re.MULTILINE | re.DOTALL)
    # parts[0] is the first chunk before first ##, parts[1] is first heading, etc.

    chunks = []
    for i in range(0, len(parts)-1, 2):
        if i+1 >= len(parts):
            break

        heading = parts[i+1].strip()
        content = parts[i].strip()

        # Add overlap to previous chunk if exists
        if chunks:
            # Get last chunk content and add 50 words (approx 100 chars)
            prev_content = chunks[-1][1] if isinstance(chunks[-1], tuple) else chunks[-1]
            prev_words = prev_content.split()
            if len(prev_words) >= 50:
                # Add 50 words from the beginning of current heading
                overlap_start = max(0, len(prev_content.split()) - 50)
                overlap_content = ' '.join(prev_content.split()[overlap_start:]) + ' ' + content
                content = overlap_content

        chunks.append((heading, content))

    return chunks

def get_doc_title(filename):
    """Extract document title from filename (before .md)"""
    return Path(filename).stem.replace('_', ' ').title()

def ingest():
    """Ingest policy files into ChromaDB"""
    # Initialize ChromaDB client
    client = Client()

    # Create or get collection
    collection = client.get_or_create_collection("helpdesk_policies")

    # Process all policy files
    policy_dir = Path("data/policies")
    for policy_file in policy_dir.glob("*.md"):
        print(f"Processing {policy_file}")

        # Read file content
        with open(policy_file, 'r', encoding='utf-8') as f:
            content = f.read()

        # Get document title
        doc_title = get_doc_title(str(policy_file))

        # Chunk by heading
        chunks = chunk_by_heading(content)

        # Prepare metadata for each chunk
        metadata_list = []
        documents = []

        for heading, content in chunks:
            # Create prefix with document title and heading
            prefix = f"<{doc_title}> {heading}"

            # Calculate chunk size (approx 50 words = ~100 chars)
            words = content.split()
            if len(words) > 50:
                # Split into smaller chunks if needed
                chunk_size = 50
                for i in range(0, len(words), chunk_size):
                    chunk_words = words[i:i+chunk_size]
                    chunk_text = ' '.join(chunk_words)
                    metadata = {
                        "source": str(policy_file),
                        "section": heading,
                        "category": "HR" if "Leave" in heading or "Maternity" in heading else "IT",
                        "doc_title": doc_title
                    }
                    documents.append(chunk_text)
                    metadata_list.append(metadata)
            else:
                # Single chunk
                documents.append(content)
                metadata = {
                    "source": str(policy_file),
                    "section": heading,
                    "category": "HR" if "Leave" in heading or "Maternity" in heading else "IT",
                    "doc_title": doc_title
                }
                metadata_list.append(metadata)

        # Add to ChromaDB
        collection.add(
            documents=documents,
            metadatas=metadata_list,
            ids=[f"{policy_file.stem}_{i}" for i in range(len(documents))]
        )
        print(f"  Added {len(documents)} chunks from {policy_file}")

    print("Ingestion complete!")

if __name__ == "__main__":
    ingest()