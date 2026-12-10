
"""Document ingestion and retrieval for the WhatsApp Business Assistant."""

import csv
import io
import os
import time
from pathlib import Path

import chromadb
import requests
from dotenv import load_dotenv
from pypdf import PdfReader


PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env", override=False)

ALLOWED_EXTENSIONS = {".pdf", ".txt", ".csv"}
MAX_FILE_SIZE = 10 * 1024 * 1024

CHUNK_SIZE = int(os.getenv("RAG_CHUNK_SIZE", "800"))
CHUNK_OVERLAP = int(os.getenv("RAG_CHUNK_OVERLAP", "150"))

EMBEDDING_MODEL = os.getenv(
    "GEMINI_EMBEDDING_MODEL", "gemini-embedding-001"
)

API_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    f"{EMBEDDING_MODEL}:embedContent"
)

CHROMA_PATH = Path(
    os.getenv("CHROMA_DB_PATH", str(PROJECT_ROOT / "data" / "chroma"))
)

CHROMA_PATH.mkdir(parents=True, exist_ok=True)

chroma_client = chromadb.PersistentClient(path=str(CHROMA_PATH))

collection = chroma_client.get_or_create_collection(
    name="business_knowledge",
    metadata={"hnsw:space": "cosine"},
)


def extract_text(filename, file_bytes):
    """Extract text from supported document formats."""

    extension = Path(filename).suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError("Unsupported file type.")

    if not file_bytes:
        raise ValueError("The uploaded document is empty.")

    if len(file_bytes) > MAX_FILE_SIZE:
        raise ValueError("Document exceeds the 10 MB upload limit.")

    if extension == ".txt":
        text = file_bytes.decode("utf-8-sig")

    elif extension == ".csv":
        content = file_bytes.decode("utf-8-sig")
        rows = csv.reader(io.StringIO(content))
        text = "\n".join(
            " | ".join(cell.strip() for cell in row)
            for row in rows
        )

    else:
        reader = PdfReader(io.BytesIO(file_bytes))
        text = "\n".join(
            page.extract_text() or ""
            for page in reader.pages
        )

    text = text.strip()

    if not text:
        raise ValueError(
            "No readable text found in the document."
        )

    return text


def split_text(text):
    """Split text into overlapping character-based chunks."""

    if CHUNK_SIZE <= 0 or CHUNK_OVERLAP < 0:
        raise ValueError("Invalid RAG chunk configuration.")

    if CHUNK_OVERLAP >= CHUNK_SIZE:
        raise ValueError(
            "Chunk overlap must be smaller than chunk size."
        )

    chunks = []
    start = 0

    while start < len(text):
        end = min(start + CHUNK_SIZE, len(text))

        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end == len(text):
            break

        start = end - CHUNK_OVERLAP

    return chunks


def generate_embedding(text, task_type="RETRIEVAL_DOCUMENT"):
    """Generate an embedding using the Gemini Developer API."""

    api_key = (
        os.getenv("GEMINI_API_KEY")
        or os.getenv("GEMMA_API_KEY")
        or ""
    ).strip().strip("\"'")

    if not api_key:
        raise RuntimeError(
            "Missing GEMINI_API_KEY or GEMMA_API_KEY."
        )

    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }

    payload = {
        "model": f"models/{EMBEDDING_MODEL}",
        "content": {
            "parts": [{"text": text}]
        },
        "taskType": task_type,
    }

    for attempt in range(3):
        try:
            response = requests.post(
                API_URL,
                headers=headers,
                json=payload,
                timeout=60,
            )
            response.raise_for_status()

            data = response.json()
            embedding = data["embedding"]["values"]

            if not embedding:
                raise ValueError("Gemini returned an empty embedding.")

            return embedding

        except requests.RequestException:
            if attempt == 2:
                raise

            time.sleep(attempt + 1)

        except (KeyError, TypeError, ValueError):
            raise RuntimeError(
                "Gemini returned an invalid embedding response."
            )

    raise RuntimeError("Embedding generation failed.")


def ingest_document(
    business_id,
    document_id,
    filename,
    file_bytes,
):
    """Extract, chunk, embed and store a business document."""

    if not isinstance(business_id, int) or business_id <= 0:
        raise ValueError("Invalid business ID.")

    if not isinstance(document_id, int) or document_id <= 0:
        raise ValueError("Invalid document ID.")

    text = extract_text(filename, file_bytes)
    chunks = split_text(text)

    embeddings = [
        generate_embedding(chunk, "RETRIEVAL_DOCUMENT")
        for chunk in chunks
    ]

    ids = [
        f"business_{business_id}_document_{document_id}_chunk_{index}"
        for index in range(len(chunks))
    ]

    metadatas = [
        {
            "business_id": business_id,
            "document_id": document_id,
            "filename": Path(filename).name,
            "chunk_index": index,
        }
        for index in range(len(chunks))
    ]

    collection.upsert(
        ids=ids,
        documents=chunks,
        embeddings=embeddings,
        metadatas=metadatas,
    )

    return {
    "document_id": document_id,
    "chunks_created": len(chunks),
    "status": "ready",
    "chunks": [
        {
            "chunk_index": index,
            "vector_id": vector_id,
        }
        for index, vector_id in enumerate(ids)
    ],
}

def search_knowledge(business_id, question, top_k=4):
    """Retrieve relevant chunks belonging only to one business."""

    if not isinstance(business_id, int) or business_id <= 0:
        raise ValueError("Invalid business ID.")

    question = question.strip()

    if not question:
        return []

    if collection.count() == 0:
        return []

    query_embedding = generate_embedding(
        question,
        "RETRIEVAL_QUERY",
    )

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(top_k, collection.count()),
        where={"business_id": business_id},
        include=["documents", "metadatas", "distances"],
    )

    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]

    return [
        {
            "text": document,
            "metadata": metadata,
            "distance": distance,
        }
        for document, metadata, distance in zip(
            documents, metadatas, distances
        )
    ]
def delete_vectors(vector_ids):
    """Remove vectors if MySQL registration fails."""
    if vector_ids:
        collection.delete(ids=vector_ids)