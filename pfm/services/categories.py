"""Árbol de categorías: consulta y cambios."""
import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ..core.enums import CategoryKind
from ..core.errors import AppError
from ..db.engine import Database
from ..db.models import Category, CategoryTranslation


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

    def names(self, category_id: int) -> dict[str, str]:
        with self._db.session() as s:
            return {t.language: t.name for t in s.get(Category, category_id).translations}

    def save(self, names: dict[str, str], *, kind: CategoryKind = CategoryKind.EXPENSE, parent_id: int | None = None,
             category_id: int | None = None) -> int:
        """`names`: {idioma: nombre}. Basta con uno; los que falten se muestran con el que haya."""
        names = {lang: " ".join(name.split())[:80] for lang, name in names.items() if name.strip()}
        if not names:
            raise AppError("error.name_required")
        with self._db.session() as s:
            if category_id:
                category = s.get(Category, category_id)
                parent_id = category.parent_id
            else:
                parent = s.get(Category, parent_id) if parent_id else None
                if parent and parent.parent_id:
                    raise AppError("error.category_depth")
                category = Category(code=f"user.{uuid.uuid4().hex[:10]}", parent_id=parent_id, position=1000,
                                    kind=parent.kind if parent else kind)
            siblings = s.scalars(select(Category).where(Category.parent_id.is_(None) if parent_id is None
                                                        else Category.parent_id == parent_id))
            for other in siblings:
                for t in other.translations:
                    if other.id != category_id and names.get(t.language, "").casefold() == t.name.casefold():
                        raise AppError("error.name_taken", name=t.name)
            s.add(category)
            current = {t.language: t for t in category.translations}
            for lang, name in names.items():
                if lang in current:
                    current[lang].name = name
                else:
                    category.translations.append(CategoryTranslation(language=lang, name=name))
            for lang in current.keys() - names.keys():
                category.translations.remove(current[lang])
            s.flush()
            return category.id

    def set_active(self, category_id: int, active: bool) -> None:
        """Desactivada, no se propone ni se asigna; los movimientos que ya la tienen la conservan."""
        with self._db.session() as s:
            category = s.get(Category, category_id)
            for c in [category, *s.scalars(select(Category).where(Category.parent_id == category_id))]:
                c.active = active
            if active and category.parent_id:
                s.get(Category, category.parent_id).active = True
