"""
Hybrid FAISS + BM25 vector store.
Each document gets:
  - FAISS index (dense vectors)
  - BM25 index (sparse keyword)
  - metadata JSON
"""
import os, json, pickle
import faiss
import numpy as np
from flask import current_app


def _path(doc_id, suffix): 
    return os.path.join(current_app.config["VECTOR_STORE_DIR"], f"doc_{doc_id}{suffix}")


def build_index(doc_id: int, embeddings: np.ndarray, chunks_metadata: list) -> str:
    dim = embeddings.shape[1]
    index = faiss.IndexFlatIP(dim)
    index.add(embeddings)
    faiss.write_index(index, _path(doc_id, ".index"))

    texts = [m["text"] for m in chunks_metadata]
    with open(_path(doc_id, "_meta.json"), "w", encoding="utf-8") as f:
        json.dump(chunks_metadata, f, ensure_ascii=False)

    # BM25 index
    try:
        from rank_bm25 import BM25Okapi
        tokenized = [t.lower().split() for t in texts]
        bm25 = BM25Okapi(tokenized)
        with open(_path(doc_id, "_bm25.pkl"), "wb") as f:
            pickle.dump(bm25, f)
    except Exception as e:
        current_app.logger.warning(f"BM25 index failed for doc {doc_id}: {e}")

    return _path(doc_id, ".index")


def search_index(doc_ids: list, query_embedding: np.ndarray,
                 query_text: str = "", top_k: int = 5,
                 hybrid_alpha: float = 0.7) -> list:
    """
    Hybrid retrieval: alpha * dense_score + (1-alpha) * bm25_score
    alpha=1.0 → pure vector; alpha=0.0 → pure BM25
    """
    qv = query_embedding.reshape(1, -1)
    all_results = []

    for doc_id in doc_ids:
        idx_path  = _path(doc_id, ".index")
        meta_path = _path(doc_id, "_meta.json")
        bm25_path = _path(doc_id, "_bm25.pkl")

        if not os.path.exists(idx_path) or not os.path.exists(meta_path):
            continue

        try:
            index = faiss.read_index(idx_path)
            with open(meta_path, "r", encoding="utf-8") as f:
                metadata = json.load(f)

            k = min(top_k, index.ntotal)
            dense_scores, indices = index.search(qv, k)

            # Normalize dense scores to [0,1]
            ds = dense_scores[0]
            ds_min, ds_max = ds.min(), ds.max()
            ds_norm = (ds - ds_min) / (ds_max - ds_min + 1e-9)

            # BM25 scores
            bm25_norm = np.zeros(k)
            if query_text and os.path.exists(bm25_path):
                try:
                    with open(bm25_path, "rb") as f:
                        bm25 = pickle.load(f)
                    tokens = query_text.lower().split()
                    all_bm25 = bm25.get_scores(tokens)
                    bm25_for_idx = np.array([all_bm25[i] if i < len(all_bm25) else 0 for i in indices[0]])
                    b_max = bm25_for_idx.max()
                    if b_max > 0:
                        bm25_norm = bm25_for_idx / b_max
                except Exception:
                    pass

            for i, (idx, d_score, b_score) in enumerate(zip(indices[0], ds_norm, bm25_norm)):
                if idx == -1: continue
                hybrid_score = hybrid_alpha * d_score + (1 - hybrid_alpha) * b_score
                chunk = metadata[idx].copy()
                chunk["score"]        = float(hybrid_score)
                chunk["dense_score"]  = float(dense_scores[0][i])
                chunk["bm25_score"]   = float(b_score)
                all_results.append(chunk)

        except Exception as e:
            current_app.logger.error(f"Search error doc {doc_id}: {e}")

    all_results.sort(key=lambda x: x["score"], reverse=True)
    return all_results[:top_k]


def delete_index(doc_id: int):
    for suffix in (".index", "_meta.json", "_bm25.pkl"):
        p = _path(doc_id, suffix)
        if os.path.exists(p):
            os.remove(p)
