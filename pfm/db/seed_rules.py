"""Establecimientos y palabras conocidas de partida. El usuario puede cambiarlos o desactivarlos."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.enums import RuleMatch, RuleOrigin
from .models import Category, ClassificationRule, Merchant, MerchantAlias

# categoría: «Nombre=ALIAS,ALIAS» o solo el nombre. Sin categoría, los comercios donde se compra de todo.
MERCHANTS = {
    "food.supermarket": "Mercadona|Lidl|Aldi|Carrefour=CARREFOUR,CARREF|Consum|Eroski|Alcampo|Ahorramas|Caprabo|Bonpreu=BONPREU,ESCLAT|"
                        "Condis|Gadis|Froiz|Hipercor|Supercor|BM Supermercados|Día=SUPERMERCADO DIA,SUPERMERCADOS DIA,DIA RETAIL|"
                        "HiperDino=HIPERDINO,SUPERDINO|Masymas|El Jamón=SUPERMERCADOS EL JAMON|Coviran|Tesco|Sainsbury's=SAINSBURYS,SAINSBURY'S",
    "food.restaurants": "McDonald's=MCDONALDS,MCDONALD'S,MC DONALDS|Burger King|KFC|Telepizza|Domino's=DOMINOS,DOMINO'S|VIPS|Foster's Hollywood=FOSTERS HOLLYWOOD,FOSTER'S HOLLYWOOD|"
                        "100 Montaditos=MONTADITOS|Goiko|Five Guys|Taco Bell|La Tagliatella=TAGLIATELLA|Ginos",
    "food.cafes": "Starbucks|Dunkin|Granier|Pans & Company=PANS & COMPANY,PANS COMPANY|Rodilla",
    "food.delivery": "Glovo|Just Eat=JUST EAT,JUSTEAT,JUST-EAT|Uber Eats=UBER EATS,UBER *EATS,UBEREATS|Deliveroo",
    "transport.fuel": "Repsol|Cepsa=CEPSA,MOEVE|Galp|Shell|Petroprix|Ballenoil|Plenoil|Petronor|BP=BP OIL,E.S. BP,ES BP",
    "transport.public": "Renfe|TMB=TMB,TRANSPORTS METROPOLITANS|Metro de Madrid=METRO DE MADRID,METRO MADRID|EMT|ALSA|Avanza Bus=AVANZABUS,AVANZA|Ouigo|Iryo",
    "transport.taxi": "Uber=UBER,UBER TRIP|Cabify|FreeNow=FREENOW,FREE NOW|Bolt=BOLT.EU,BOLT",
    "transport.parking": "EMPARK=EMPARK,TELPARK|Saba=SABA APARCAMIENTOS,SABA PARKING|Indigo Park=INDIGO PARK|EasyPark|ElParking",
    "shopping.clothing": "Zara|H&M=H&M,HM.COM|Primark|Mango|Pull&Bear=PULL&BEAR,PULL BEAR|Bershka|Stradivarius|Massimo Dutti|Uniqlo|Shein|Zalando|Cortefiel|Springfield|C&A|Vinted",
    "shopping.footwear": "Foot Locker|Deichmann|Camper|Skechers",
    "shopping.electronics": "MediaMarkt=MEDIAMARKT,MEDIA MARKT|PcComponentes=PCCOMPONENTES,PC COMPONENTES|Apple Store=APPLE STORE,APPLE RETAIL|K-Tuin|Coolmod",
    "shopping.home": "Leroy Merlin|Bricomart=BRICOMART,OBRAMAT|Zara Home|Bauhaus|Bricor|Tiger=FLYING TIGER",
    "shopping.furniture": "IKEA|Conforama|Maisons du Monde|Kave Home",
    "leisure.travel": "Booking.com=BOOKING.COM,BOOKING|Airbnb|Ryanair|Vueling|Iberia|easyJet|Air Europa|eDreams|Expedia",
    "leisure.cinema": "Cinesa|Yelmo|Kinépolis=KINEPOLIS|Ocine",
    "leisure.sports": "Decathlon|Basic-Fit=BASIC-FIT,BASIC FIT|McFit|Altafit|VivaGym|Sprinter",
    "leisure.subscriptions": "Netflix|Spotify|HBO Max=HBO|Disney+=DISNEY PLUS,DISNEYPLUS,DISNEY+|DAZN|Filmin|YouTube Premium=YOUTUBE PREMIUM,YOUTUBEPREMIUM|"
                             "Apple Services=APPLE.COM/BILL,APPLE.COM BILL|Amazon Prime=AMAZON PRIME,PRIME VIDEO|iCloud",
    "leisure.entertainment": "Steam=STEAM,STEAMGAMES|PlayStation|Nintendo|Ticketmaster|Entradas.com=ENTRADAS.COM",
    "housing.electricity": "Endesa|Iberdrola|EDP=EDP,EDP ENERGIA|Holaluz|TotalEnergies=TOTALENERGIES|Octopus Energy",
    "housing.gas": "Naturgy|Nedgia",
    "housing.water": "Canal de Isabel II=CANAL DE ISABEL,CANAL ISABEL|Aigües de Barcelona=AIGUES DE BARCELONA|Emasesa|Aqualia|Hidraqua",
    "housing.internet": "Movistar=MOVISTAR,TELEFONICA|Vodafone|Orange|Yoigo|MásMóvil=MASMOVIL|Digi=DIGI SPAIN,DIGI MOBIL|Pepephone|O2|Lowi|Jazztel|Simyo",
    "health.insurance": "Sanitas|Adeslas=ADESLAS,SEGURCAIXA|DKV|Asisa",
    "health.dentist": "Vitaldent|Dentix",
    "other.pets": "Kiwoko|Tiendanimal",
    "": "Amazon=AMAZON,AMZN|El Corte Inglés=EL CORTE INGLES,CORTE INGLES|AliExpress=ALIEXPRESS|Fnac|PayPal|Temu|eBay|Worten|Costco|Action",
}
# Palabras que describen la actividad, si no se reconoce el comercio.
KEYWORDS = {
    "food.supermarket": "SUPERMERCADO|SUPERMERCADOS|FRUTERIA|CARNICERIA|PESCADERIA|PANADERIA|ALIMENTACION|SUPERMARKET|超市",
    "food.restaurants": "RESTAURANTE|RTE|PIZZERIA|HAMBURGUESERIA|TABERNA|ASADOR|MESON|RESTAURANT|SUSHI|KEBAB|餐厅|饭店|餐饮",
    "food.cafes": "CAFETERIA|CAFE|COFFEE|HELADERIA|咖啡",
    "food.delivery": "外卖|美团|饿了么",
    "transport.fuel": "GASOLINERA|ESTACION DE SERVICIO|E.S|GASOLEOS|加油",
    "transport.public": "METRO|AUTOBUSES|CERCANIAS|BONOBUS|地铁|公交",
    "transport.taxi": "TAXI|出租车|滴滴", "transport.parking": "PARKING|APARCAMIENTO|APARCAMIENTOS|ORA|停车",
    "transport.maintenance": "TALLER|TALLERES|NEUMATICOS|ITV",
    "shopping.footwear": "ZAPATERIA|CALZADOS", "shopping.home": "FERRETERIA|BAZAR", "shopping.furniture": "MUEBLES",
    "health.pharmacy": "FARMACIA|FARMACIAS|FCIA|PHARMACY|PARAFARMACIA|药店|药房",
    "health.dentist": "DENTAL|DENTISTA|ODONTOLOGIA|牙科", "health.doctor": "CLINICA|HOSPITAL|FISIOTERAPIA|OPTICA|医院",
    "leisure.sports": "GIMNASIO|GYM|POLIDEPORTIVO|PADEL", "leisure.travel": "HOTEL|HOSTAL|APARTAMENTOS|AEROLINEAS|酒店",
    "leisure.cinema": "CINE|CINES|CINEMA|电影",
    "housing.rent": "ALQUILER|房租", "housing.mortgage": "HIPOTECA|PRESTAMO HIPOTECARIO", "housing.community": "COMUNIDAD DE PROPIETARIOS|COM PROP|CDAD PROP|物业",
    "other.education": "COLEGIO|UNIVERSIDAD|ACADEMIA|LIBRERIA|GUARDERIA|ESCUELA", "other.pets": "VETERINARIA|VETERINARIO",
    "other.taxes": "AGENCIA TRIBUTARIA|AEAT|IRPF|IBI|IMPUESTO|IMPUESTOS|TRIBUTOS|HACIENDA",
    "other.bank_fees": "COMISION|COMISIONES|MANTENIMIENTO DE CUENTA|手续费",
    "income.salary": "NOMINA|NOMINAS|HABERES|SALARY|PAYROLL|工资", "income.interest": "INTERESES|INTEREST|利息",
    "income.benefits": "PENSION|SEPE|PRESTACION|SEGURIDAD SOCIAL|INSS",
}


def seed_rules(session: Session) -> None:
    """Una sola vez, también en bases creadas antes de que existieran las reglas."""
    if session.scalar(select(Merchant.id).limit(1)) or session.scalar(select(ClassificationRule.id).limit(1)):
        return
    codes = dict(session.execute(select(Category.code, Category.id)).all())
    for code, entries in MERCHANTS.items():
        for entry in entries.split("|"):
            name, _, aliases = entry.partition("=")
            session.add(Merchant(name=name, default_category_id=codes.get(code), aliases=[
                MerchantAlias(normalized_concept=a) for a in (aliases or name.upper()).split(",")]))
    for code, words in KEYWORDS.items():
        session.add_all(ClassificationRule(match=RuleMatch.KEYWORD, pattern=w, category_id=codes[code],
                                           origin=RuleOrigin.SYSTEM) for w in words.split("|"))
