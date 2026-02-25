"""
Embedding provider abstraction.
Supports: local (sentence-transformers), gemini, openai
"""
import os
import numpy as np
from flask import current_app


_local_model = None


def _get_local_model():
    global _local_model
    if _local_model is None:
        from sentence_transformers import SentenceTransformer
        model_name = current_app.config.get("LOCAL_EMBEDDING_MODEL", "all-MiniLM-L6-v2")
        current_app.logger.info(f"Loading local embedding model: {model_name}")
        _local_model = SentenceTransformer(model_name)
    return _local_model


def embed_texts(texts: list[str]) -> np.ndarray:
    """Embed a list of text strings. Returns numpy array of shape (n, dim)."""
    provider = current_app.config.get("EMBEDDING_PROVIDER", "local")

    if provider == "local":
        model = _get_local_model()
        embeddings = model.encode(texts, show_progress_bar=False, normalize_embeddings=True)
        return np.array(embeddings, dtype=np.float32)

    elif provider == "gemini":
        import google.generativeai as genai
        genai.configure(api_key=current_app.config["GEMINI_API_KEY"])
        result = []
        for text in texts:
            res = genai.embed_content(
                model="models/text-embedding-004",
                content=text,
                task_type="retrieval_document",
            )
            result.append(res["embedding"])
        return np.array(result, dtype=np.float32)

    elif provider == "openai":
        from openai import OpenAI
        client = OpenAI(api_key=current_app.config["OPENAI_API_KEY"])
        response = client.embeddings.create(
            model="text-embedding-3-small",
            input=texts,
        )
        result = [item.embedding for item in response.data]
        return np.array(result, dtype=np.float32)

    else:
        raise ValueError(f"Unknown embedding provider: {provider}")


def embed_query(query: str) -> np.ndarray:
    """Embed a single query string. Returns 1D numpy array."""
    provider = current_app.config.get("EMBEDDING_PROVIDER", "local")

    if provider == "local":
        model = _get_local_model()
        emb = model.encode([query], show_progress_bar=False, normalize_embeddings=True)
        return np.array(emb[0], dtype=np.float32)

    elif provider == "gemini":
        import google.generativeai as genai
        genai.configure(api_key=current_app.config["GEMINI_API_KEY"])
        res = genai.embed_content(
            model="models/text-embedding-004",
            content=query,
            task_type="retrieval_query",
        )
        return np.array(res["embedding"], dtype=np.float32)

    elif provider == "openai":
        from openai import OpenAI
        client = OpenAI(api_key=current_app.config["OPENAI_API_KEY"])
        response = client.embeddings.create(
            model="text-embedding-3-small",
            input=[query],
        )
        return np.array(response.data[0].embedding, dtype=np.float32)

    else:
        raise ValueError(f"Unknown embedding provider: {provider}")
