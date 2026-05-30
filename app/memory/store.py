"""Memory store and retrieve."""

import hashlib
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.memory.client import MemoryClient
from app.models import MemoryIndex
from app.providers.deepseek.client import DeepSeekClient


class MemoryStore:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.qdrant = MemoryClient.get()
        self.deepseek = DeepSeekClient()

    async def store(
        self,
        content: str,
        entry_type: str,
        title: str | None = None,
        asset_id: UUID | None = None,
        recommendation_id: UUID | None = None,
    ) -> MemoryIndex | None:
        content_hash = hashlib.sha256(content.encode()).hexdigest()
        existing = await self.session.execute(
            select(MemoryIndex).where(MemoryIndex.content_hash == content_hash)
        )
        row = existing.scalar_one_or_none()
        if row:
            row.access_count += 1
            await self.session.commit()
            return row

        point_id = uuid4()
        vector = await self.deepseek.embed_text(content)

        self.qdrant.upsert(
            str(point_id),
            vector,
            {"entry_type": entry_type, "title": title or "", "summary": content[:500]},
        )

        mem = MemoryIndex(
            id=uuid4(),
            qdrant_point_id=point_id,
            entry_type=entry_type,
            content_hash=content_hash,
            title=title,
            summary=content[:500],
            asset_id=asset_id,
            recommendation_id=recommendation_id,
        )
        self.session.add(mem)
        await self.session.commit()
        return mem

    async def retrieve(self, query: str, entry_type: str | None = None, limit: int = 10) -> list[dict]:
        vector = await self.deepseek.embed_text(query)
        return self.qdrant.search(vector, limit=limit, entry_type=entry_type)
