"""Qdrant memory client with graceful fallback."""

import structlog
from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, PointStruct, VectorParams

from app.config import settings

logger = structlog.get_logger(__name__)

VECTOR_SIZE = 384


class MemoryClient:
    _instance: "MemoryClient | None" = None

    def __init__(self):
        self._client: QdrantClient | None = None
        self._available = False
        try:
            self._client = QdrantClient(url=settings.qdrant_url)
            self._ensure_collection()
            self._available = True
        except Exception as e:
            logger.warning("qdrant_unavailable", error=str(e))

    @classmethod
    def get(cls) -> "MemoryClient":
        if cls._instance is None:
            cls._instance = MemoryClient()
        return cls._instance

    @property
    def available(self) -> bool:
        return self._available and self._client is not None

    def _ensure_collection(self) -> None:
        if not self._client:
            return
        collections = [c.name for c in self._client.get_collections().collections]
        if settings.qdrant_collection not in collections:
            self._client.create_collection(
                collection_name=settings.qdrant_collection,
                vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
            )

    def upsert(self, point_id: str, vector: list[float], payload: dict) -> bool:
        if not self.available or not self._client:
            return False
        try:
            self._client.upsert(
                collection_name=settings.qdrant_collection,
                points=[PointStruct(id=point_id, vector=vector, payload=payload)],
            )
            return True
        except Exception as e:
            logger.warning("qdrant_upsert_failed", error=str(e))
            return False

    def search(self, vector: list[float], limit: int = 10, entry_type: str | None = None) -> list[dict]:
        if not self.available or not self._client:
            return []
        try:
            query_filter = None
            if entry_type:
                from qdrant_client.http.models import FieldCondition, Filter, MatchValue

                query_filter = Filter(
                    must=[FieldCondition(key="entry_type", match=MatchValue(value=entry_type))]
                )
            results = self._client.search(
                collection_name=settings.qdrant_collection,
                query_vector=vector,
                limit=limit,
                query_filter=query_filter,
            )
            return [{"id": str(r.id), "score": r.score, **r.payload} for r in results]
        except Exception as e:
            logger.warning("qdrant_search_failed", error=str(e))
            return []
