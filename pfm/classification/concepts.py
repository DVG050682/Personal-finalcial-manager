"""Qué parte de un concepto bancario identifica al comercio, y qué parte se puede enviar fuera."""
import re
from collections.abc import Iterable

from ..importing.values import normalize

# Palabras del banco, no del comercio. Se quitan solo del principio.
_PREFIXES = set("""COMPRA COMPRAS TARJ TARJETA TARJETAS PAGO PAGOS EN CON DE DEL LA EL A POR MOVIL CONTACTLESS TPV VISA MASTERCARD
OPERACION CARGO ADEUDO RECIBO RECIB ONLINE INTERNET PURCHASE CARD PAYMENT TO AT POS DEBIT CREDIT EUR""".split())
# Conceptos que casi siempre llevan el nombre de una persona. No salen nunca del ordenador.
_PERSONAL = re.compile(
    r"\b(BIZUM|TRANSF\w*|TRASPASO\w*|TRF|NOMINA\w*|HABERES|PENSION\w*|ORDENANTE|BENEFICIARIO|A FAVOR|FAVOR DE|ALQUILER|PRESTAMO"
    r"|HIPOTECA|TRANSFER\w*|PAYROLL|SALARY|WIRE|SENT|RECEIVED|FROM|DONACION|HERENCIA|EMBARGO|JUZGADO)\b"
    r"|转账|汇款|工资|微信|支付宝|红包")
# Demasiado generales para aprender de ellos: «BIZUM» a secas no dice en qué se gastó.
_GENERIC = set("""BIZUM TRANSFERENCIA TRANSFERENCIAS TRASPASO TRANSFER RECIBO PAGO COMPRA CARGO ABONO INGRESO ADEUDO TARJETA
VARIOS OTROS""".split())


def concept_key(concept: str) -> str:
    """Lo que se repite entre compras del mismo comercio: sin números de tarjeta, fechas, tiendas ni referencias."""
    text = normalize(concept)
    words = [w for w in re.split(r"[^\w&'.]+", text) if w.strip("._'") and not re.search(r"\d", w)]
    words = [w.strip("._'") for w in words]
    while words and words[0] in _PREFIXES:
        words.pop(0)
    return " ".join(words) or text


def can_learn(key: str) -> bool:
    return key not in _GENERIC and sum(c.isalpha() for c in key) >= 2


def anonymize(concept: str, private_words: Iterable[str] = ()) -> str | None:
    """Lo único que se enviaría a la IA, o None si no debe enviarse nada."""
    if _PERSONAL.search(normalize(concept)) or "@" in concept:
        return None
    private = {w for text in private_words for w in normalize(text).split() if len(w) > 2}
    words = [w for w in concept_key(concept).split() if w not in private and not re.search(r"\d", w)]
    key = " ".join(words)[:120]
    return key if can_learn(key) and sum(c.isalpha() for c in key) >= 3 or re.search(r"[\u4e00-\u9fff]{2}", key) else None
