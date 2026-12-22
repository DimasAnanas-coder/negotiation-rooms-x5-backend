from collections.abc import Sequence
from dataclasses import dataclass

from app.infrastructure.models import Resource


@dataclass(frozen=True)
class ResourcePage:
    data: Sequence[Resource]
    total: int
    limit: int
    offset: int

    @property
    def has_more(self) -> bool:
        return self.offset + len(self.data) < self.total
