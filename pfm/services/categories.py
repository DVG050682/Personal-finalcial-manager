"""Consulta del árbol de categorías."""
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ..core.enums import CategoryKind
from ..db.engine import Database
from ..db.models import Category


@dataclass
class CategoryNode:
    id: int
    code: str
    name: str
    kind: CategoryKind
    active: bool
    children: list["CategoryNode"] = field(default_factory=list)


def category_name(category: Category, language: str) -> str:
    """En el idioma pedido; si falta, en español, en el primero que haya o, en último caso, el código."""
    names = {t.language: t.name for t in category.translations}
    return names.get(language) or names.get("es") or next(iter(names.values()), category.code)


class CategoryService:
    def __init__(self, db: Database):
        self._db = db

    def tree(self, language: str) -> list[CategoryNode]:
        with self._db.session() as s:
            rows = s.scalars(select(Category).options(selectinload(Category.translations))
                             .order_by(Category.position, Category.id)).all()
        nodes = {c.id: CategoryNode(c.id, c.code, category_name(c, language), c.kind, c.active) for c in rows}
        for c in rows:
            if c.parent_id:
                nodes[c.parent_id].children.append(nodes[c.id])
        return [nodes[c.id] for c in rows if not c.parent_id]
