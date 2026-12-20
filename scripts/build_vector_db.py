"""Script pembangun Vector DB ChromaDB persistent dari data/dummy/knowledge_base.jsonl."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.config import VECTOR_COLLECTION_NAME, get_config, setup_logging
from app.vector import get_embedding_model, get_kb_collection

setup_logging()
logger = logging.getLogger("build_vector_db")


def build_vector_store(
    kb_path: Path | None = None,
    vector_path: Path | None = None,
) -> int:
    cfg = get_config()
    source_file = kb_path or (BASE_DIR / "data" / "dummy" / "knowledge_base.jsonl")
    target_vector = vector_path or cfg.vector_path

    if not source_file.exists():
        raise FileNotFoundError(f"File knowledge base tidak ditemukan: {source_file}")

    records = []
    with source_file.open("r", encoding="utf-8") as f:
        for line_no, raw_line in enumerate(f, start=1):
            line = raw_line.strip()
            if not line:
                continue
            item = json.loads(line)
            records.append(item)

    if not records:
        raise ValueError("Knowledge base kosong, tidak ada dokumen untuk diindeks.")

    logger.info("Membaca %d dokumen dari %s", len(records), source_file)

    model = get_embedding_model()
    texts = [f"{r['judul']}\n{r['isi']}" for r in records]
    embeddings = model.encode(texts, normalize_embeddings=True, show_progress_bar=False).tolist()

    collection = get_kb_collection(target_vector)
    collection.upsert(
        ids=[r["id"] for r in records],
        documents=[r["isi"] for r in records],
        embeddings=embeddings,
        metadatas=[
            {
                "kategori": r["kategori"],
                "judul": r["judul"],
                "sumber": r.get("sumber", "internal"),
            }
            for r in records
        ],
    )

    total = collection.count()
    logger.info(
        "Vector DB selesai dibangun di %s (collection='%s', total=%d dokumen).",
        target_vector,
        VECTOR_COLLECTION_NAME,
        total,
    )
    return total


if __name__ == "__main__":
    build_vector_store()
