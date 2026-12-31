"""Una familia inventada, para las capturas del manual. Ningún dato es real."""
from datetime import date, timedelta
from decimal import Decimal as D
from pathlib import Path

from openpyxl import Workbook

from pfm.core.paths import DataPaths
from pfm.finance.periods import add_months
from pfm.services.app import App
from pfm.services.movements import MovementData
from pfm.services.recurring import RecurringData

NAMES = {"es": ("Cuenta nómina", "Cuenta de ahorro", "Visa", "Dentista", "Seguro del coche"),
         "en": ("Salary account", "Savings account", "Visa", "Dentist", "Car insurance"),
         "zh": ("工资账户", "储蓄账户", "Visa", "牙医", "汽车保险")}
IBAN = "ES9121000418450200051332"  # el de ejemplo del Banco de España
# (concepto, importe base, cuánto sube cada mes, día)
SHOPS = (("MERCADONA", 210, 4, 9), ("LIDL", 62, 2, 16), ("REPSOL ESTACION 114", 55, 1, 20), ("NETFLIX", 12.99, 0, 3),
         ("ZARA", 34, 3, 21), ("IKEA", 25, 5, 14), ("FARMACIA CENTRAL", 11, 1, 11), ("DECATHLON", 18, 1, 25),
         ("RENFE", 24, 1, 6), ("RESTAURANTE EL PUERTO", 46, 2, 27))


def _month(app: App, account: int, savings: int, first: date, n: int) -> None:
    def put(day: int, concept: str, amount: float, where: int = account) -> None:
        amount = D(str(round(amount, 2)))
        app.movements.save(MovementData(first.replace(day=day), concept, amount, where, "expense" if amount < 0 else "income"))
    wave = (0, 6, -4, 9, 3, 14, 22, 18, 2, -3, 8, 26)[first.month - 1]
    put(1, "NOMINA EMPRESA SL", 2050 + 60 * (n > 11))
    put(2, "ALQUILER PISO", -720)
    put(5, "TRASPASO A AHORRO", -200)
    put(6, "TRASPASO DE NOMINA", 200, savings)
    for concept, base, step, day in SHOPS:
        put(day, concept, -(base + (step * wave / 4 + n * 0.8 if step else 0)))


def build(folder: Path, language: str) -> tuple[App, int]:
    """Dos años hasta el mes pasado. Devuelve la aplicación abierta y la cuenta principal."""
    today = date.today()
    app = App(DataPaths(folder))
    app.open()
    app.settings.set("language", language)
    app.settings.set("drive_folder_name", {"es": "Finanzas", "en": "Finances", "zh": "家庭财务"}[language])
    main_name, savings_name, card, dentist, insurance = NAMES[language]
    ana, luis = app.people.save_user("Ana"), app.people.save_user("Luis")
    account = app.people.save_account(name=main_name, type="checking", currency="EUR", holder_ids=[ana, luis], bank="Banco Uno", iban=IBAN)
    savings = app.people.save_account(name=savings_name, type="savings", currency="EUR", holder_ids=[ana, luis], bank="Banco Dos")
    app.people.save_card(name=card, type="credit", account_id=account, holder_id=ana, last4="1234")
    start = date(today.year - 1, 1, 1)
    months = (today.year - start.year) * 12 + today.month - 1
    for n in range(months):
        _month(app, account, savings, add_months(start, n), n)
    last = add_months(start, months - 1)
    for day, concept, amount, where in ((8, "COMERCIO RARO 88", "-41.30", account), (12, "TIENDA LOLA", "-23.50", account),
                                        (13, "ACADEMIA NORTE", "-65", account), (18, "ENVIO", "-50", account), (19, "RECIBIDO", "50", savings)):
        app.movements.save(MovementData(last.replace(day=day), concept, D(amount), where, "expense" if amount[0] == "-" else "income"))
    app.classification.classify_pending()
    app.connect()
    codes = {c.code: c.id for parent in app.categories.tree(language) for c in (parent, *parent.children)}
    app.movements.save(MovementData(last.replace(day=10), "SEGURO HOGAR ANUAL", D(-240), account, "expense", codes["housing"],
                                    accrual=(last.replace(day=1), add_months(last.replace(day=1), 12) - timedelta(days=1))))
    for code, amount in (("food", 300), ("transport", 95), ("leisure", 60), ("housing", 1000)):
        app.budgets.save(codes[code], None, "monthly", D(amount), today=start)
    app.budgets.save(None, None, "annual", D(16500), today=start)
    app.recurring.save(RecurringData("Netflix", D("12.99"), "EUR", "month", add_months(start, months).replace(day=3), category_id=codes["leisure"]))
    app.calendar.save(dentist, today - timedelta(days=2), D(80), "EUR")
    app.calendar.save(insurance, today + timedelta(days=24), D(310), "EUR", codes["transport"])
    return app, account


def statement(folder: Path, app: App) -> Path:
    """Extracto del mes en curso, con un repetido y una fila que corregir."""
    first = date.today().replace(day=1)
    book = Workbook()
    sheet = book.active
    sheet.append([f"IBAN {IBAN}"])
    sheet.append(["Fecha", "Concepto", "Importe", "Saldo"])
    before = add_months(first, -1)
    repeated = next(m for m in app.movements.search(text="DECATHLON") if m.operation_date == before.replace(day=25))
    balance = D("3000")
    rows = [(before.replace(day=25), "DECATHLON", repeated.amount), (first, "NOMINA EMPRESA SL", "2110"), (first.replace(day=2), "ALQUILER PISO", "-720"),
            (first.replace(day=4), "MERCADONA", "-58.20"), (first.replace(day=6), "PELUQUERIA MARI", "-18"),
            (first.replace(day=7), "REPSOL ESTACION 114", "-61.40"), (None, "FARMACIA CENTRAL", "-9.75"),
            (first.replace(day=11), "AMAZON", "-32.99"), (first.replace(day=13), "RESTAURANTE EL PUERTO", "-44.10")]
    for day, concept, amount in rows:
        amount = D(amount)
        balance += amount
        sheet.append([f"{day:%d/%m/%Y}" if day else "32/01/2026", concept, float(amount), float(balance)])
    path = folder / "extracto-banco-uno.xlsx"
    book.save(path)
    return path
