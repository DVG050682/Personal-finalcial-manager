"""Categorías iniciales. Los códigos son permanentes; los nombres se pueden cambiar."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.enums import CategoryKind
from .models import Category, CategoryTranslation

LANGUAGES = ("es", "en", "zh")

# (código, español, inglés, chino, subcategorías)
CATEGORIES = [
    ("housing", "Vivienda", "Housing", "住房", [
        ("rent", "Alquiler", "Rent", "房租"),
        ("mortgage", "Hipoteca", "Mortgage", "房贷"),
        ("electricity", "Electricidad", "Electricity", "电费"),
        ("water", "Agua", "Water", "水费"),
        ("gas", "Gas", "Gas", "燃气费"),
        ("internet", "Internet", "Internet", "网络费"),
        ("community", "Comunidad", "Building fees", "物业费"),
        ("maintenance", "Mantenimiento", "Maintenance", "房屋维修"),
    ]),
    ("food", "Alimentación", "Food", "餐饮食品", [
        ("supermarket", "Supermercado", "Supermarket", "超市"),
        ("restaurants", "Restaurantes", "Restaurants", "餐馆"),
        ("cafes", "Cafeterías", "Cafés", "咖啡馆"),
        ("delivery", "Comida a domicilio", "Food delivery", "外卖"),
    ]),
    ("transport", "Transporte", "Transport", "交通", [
        ("fuel", "Gasolina", "Fuel", "加油"),
        ("public", "Transporte público", "Public transport", "公共交通"),
        ("taxi", "Taxi", "Taxi", "出租车"),
        ("parking", "Parking", "Parking", "停车费"),
        ("insurance", "Seguros", "Insurance", "车辆保险"),
        ("maintenance", "Mantenimiento del vehículo", "Vehicle maintenance", "车辆保养"),
    ]),
    ("shopping", "Compras", "Shopping", "购物", [
        ("clothing", "Ropa", "Clothing", "服装"),
        ("footwear", "Calzado", "Footwear", "鞋类"),
        ("electronics", "Electrónica", "Electronics", "电子产品"),
        ("home", "Hogar", "Home", "家居用品"),
        ("furniture", "Muebles", "Furniture", "家具"),
        ("other", "Otros", "Other", "其他购物"),
    ]),
    ("leisure", "Ocio", "Leisure", "休闲娱乐", [
        ("travel", "Viajes", "Travel", "旅行"),
        ("cinema", "Cine", "Cinema", "电影"),
        ("sports", "Deportes", "Sports", "运动"),
        ("subscriptions", "Suscripciones", "Subscriptions", "订阅服务"),
        ("entertainment", "Entretenimiento", "Entertainment", "娱乐"),
    ]),
    ("health", "Salud", "Health", "医疗健康", [
        ("pharmacy", "Farmacia", "Pharmacy", "药店"),
        ("doctor", "Médico", "Doctor", "看病"),
        ("dentist", "Dentista", "Dentist", "牙科"),
        ("insurance", "Seguros médicos", "Health insurance", "医疗保险"),
    ]),
    ("other", "Otros", "Other", "其他", [
        ("education", "Educación", "Education", "教育"),
        ("pets", "Mascotas", "Pets", "宠物"),
        ("gifts", "Regalos", "Gifts", "礼物"),
        ("taxes", "Impuestos", "Taxes", "税费"),
        ("bank_fees", "Comisiones bancarias", "Bank fees", "银行手续费"),
    ]),
    ("income", "Ingresos", "Income", "收入", [
        ("salary", "Nómina", "Salary", "工资"),
        ("benefits", "Prestaciones", "Benefits", "福利补贴"),
        ("interest", "Intereses", "Interest", "利息"),
        ("other", "Otros ingresos", "Other income", "其他收入"),
    ]),
]


def seed_categories(session: Session) -> None:
    """Solo en una base vacía. Las categorías que se añadan en el futuro irán en una migración."""
    if session.scalar(select(Category.id).limit(1)) is not None:
        return
    for position, (code, *names, children) in enumerate(CATEGORIES):
        kind = CategoryKind.INCOME if code == "income" else CategoryKind.EXPENSE
        parent = _category(code, names, kind, position)
        session.add(parent)
        session.flush()
        for child_position, (child, *child_names) in enumerate(children):
            category = _category(f"{code}.{child}", child_names, kind, child_position)
            category.parent_id = parent.id
            session.add(category)


def _category(code: str, names: list[str], kind: CategoryKind, position: int) -> Category:
    return Category(code=code, kind=kind, is_system=True, position=position, translations=[
        CategoryTranslation(language=lang, name=name) for lang, name in zip(LANGUAGES, names, strict=True)])
