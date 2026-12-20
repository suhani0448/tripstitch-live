from functools import lru_cache
import math
from fastembed import TextEmbedding

EMBEDDING_MODEL = "BAAI/bge-base-en-v1.5"
EMBEDDING_DIMS = 768


@lru_cache(maxsize=1)
def _get_model() -> TextEmbedding:
    """Load the 768-d ONNX embedding model once per process."""
    return TextEmbedding(model_name=EMBEDDING_MODEL)


def _l2_normalize(values: list[float]) -> list[float]:
    """Ensure unit-length vectors for exact cosine similarity in pgvector."""
    norm = math.sqrt(sum(v * v for v in values))
    if norm == 0.0:
        return values
    return [v / norm for v in values]


def embed_document(text: str) -> list[float]:
    """Generate a normalized 768-d embedding for indexing a policy document chunk."""
    model = _get_model()
    vector = list(model.passage_embed([text]))[0].tolist()
    return _l2_normalize(vector)


def embed_query(text: str) -> list[float]:
    """Generate a normalized 768-d embedding for searching policies at runtime."""
    model = _get_model()
    vector = list(model.query_embed([text]))[0].tolist()
    return _l2_normalize(vector)
