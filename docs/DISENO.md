# Diseño

Estado: validado el 31/12/2026. Las 9 fases están implementadas (versión 1.0.0.0).

## 1. Análisis de los requisitos

Lo que condiciona el diseño:

| Requisito | Consecuencia |
|---|---|
| No duplicar, perder ni malinterpretar movimientos | Zona de revisión separada de los movimientos definitivos; nada pasa de una a otra sin confirmar |
| Auditar cada movimiento | Cada movimiento enlaza con *todos* los documentos donde aparece, con su fila y texto original |
| Precisión decimal | Importes guardados como enteros; los `float` se rechazan |
| Muchos años de uso | Migraciones versionadas, con copia previa y vuelta atrás completa si fallan |
| Tres idiomas | Códigos internos fijos (`food.supermarket`); el nombre visible es un dato aparte |
| Privacidad | Todo en local. No se guarda el IBAN completo ni el número de tarjeta |

Los puntos que admitían varias interpretaciones se resuelven en el apartado 4 y se resumen en el 9.

## 2. Arquitectura

Las dependencias van solo hacia abajo:

```
ui            PySide6. Pinta y recoge datos; no contiene reglas de negocio
services      Casos de uso: personas y cuentas, categorías, ajustes, copias, arranque
db            Modelos SQLAlchemy, tipos propios, auditoría y migraciones Alembic
core          Enumerados, monedas, IBAN, rutas y errores. Sin dependencias
finance       Totales, prorrateo, reparto, vínculos y recurrentes. Cálculo puro con Decimal
classification Reglas, anonimización y cliente de la IA. Lógica pura
importing     Lectura de extractos, formatos y duplicados. Lógica pura: ni base de datos ni ventanas
reports       Contenido de los informes por idioma y escritura en Excel. No toca la base de datos
drive         Permiso de Google, llamadas a Drive y reglas de subida. No toca la base de datos
i18n          Textos en JSON (es, en, zh). Lo usan ui y los informes
```

`services`, `db` y `core` no importan PySide6 (hay una prueba que lo vigila), así que se prueban sin abrir ventanas.
Los errores previstos son `AppError("clave", datos)`: llevan una clave de traducción, no un texto en un idioma concreto.

### Estructura de carpetas

```
personal_finance_manager/
  main.py                   Arranque
  pfm/core/                 enums, currencies, iban, paths, errors
  pfm/db/                   engine, types, audit, migrate, seed
  pfm/db/models/            accounts, imports, ledger, classification, planning, system
  pfm/db/migrations/        Alembic (versions/0001_…)
  pfm/services/             app, people, categories, settings, backups
  pfm/i18n/locales/         es.json, en.json, zh.json
  pfm/ui/                   ventana principal y páginas
  tests/
  docs/
```

Los datos **no** están en la carpeta del proyecto, sino en `%LOCALAPPDATA%\PersonalFinanceManager`: así no acaban en un
repositorio ni en una carpeta sincronizada. La variable `PFM_DATA_DIR` permite usar otra, por ejemplo para pruebas.

## 3. Modelo de base de datos

Correspondencia con las tablas que pedías:

| Tu propuesta | Tablas | Diferencia |
|---|---|---|
| Users | `users` | |
| Accounts | `accounts`, `account_holders`, `banks` | Una cuenta puede tener varios titulares (conjunta) |
| Cards | `cards` | Solo los 4 últimos dígitos |
| ImportFiles | `import_files`, `bank_profiles` | |
| ImportHistory | `import_batches`, `staged_transactions` | Una importación agrupa varios archivos. Sus filas se revisan en `staged_transactions` |
| Transactions | `transactions`, `transaction_sources`, `transaction_shares` | Documentos de origen y reparto entre personas, aparte |
| Categories | `categories`, `category_translations` | Una subcategoría es una categoría con `parent_id` |
| Merchants | `merchants`, `merchant_aliases` | AMAZON PRIME y AMAZON EU son alias de Amazon |
| ClassificationRules | `classification_rules` | |
| RecurringExpenses | `recurring_expenses`, `scheduled_payments` | La segunda es el calendario de pagos |
| Budgets | `budgets`, `budget_alerts` | |
| Transfers | `transfers` | También une pagos de tarjeta y reembolsos |
| AIClassificationCache | `ai_classification_cache` | |
| Settings, AuditLog | `settings`, `audit_log` | |
| (nuevas) | `exchange_rates`, `report_files` | Cambio de divisa; estado de cada Excel y su copia en Drive |

### Relaciones principales

```mermaid
erDiagram
    users }o--o{ accounts : "account_holders"
    banks ||--o{ accounts : ""
    accounts ||--o{ cards : "se liquida en"
    users ||--o{ cards : "titular"
    import_batches ||--o{ import_files : "agrupa"
    import_files ||--o{ staged_transactions : "filas por revisar"
    staged_transactions |o--o| transactions : "se convierte en"
    transactions ||--o{ transaction_sources : "aparece en"
    import_files ||--o{ transaction_sources : ""
    accounts ||--o{ transactions : ""
    cards |o--o{ transactions : ""
    categories |o--o{ transactions : ""
    categories |o--o{ categories : "subcategorías"
    merchants |o--o{ transactions : ""
    transactions ||--o{ transaction_shares : "reparto"
    users ||--o{ transaction_shares : ""
    transactions ||--o{ transfers : "salida y entrada"
    recurring_expenses ||--o{ scheduled_payments : "genera"
    scheduled_payments |o--o| transactions : "pagado con"
    categories |o--o{ budgets : ""
```

### Integridad

- Claves foráneas activas en todas las conexiones. Lo que tiene movimientos no se puede borrar: se desactiva.
- Un movimiento importado no se puede borrar físicamente; se anula (`voided_at`) y deja de contar.
- Restricciones en la propia base: signo según el tipo de movimiento, fechas de periodo coherentes, porcentajes entre 0 y 100,
  valores cerrados para los estados.
- Un mismo documento (SHA-256) no puede constar como importado dos veces.
- `audit_log` solo admite altas: dos disparadores impiden modificarlo o borrarlo.

## 4. Decisiones de datos

- **Importes.** SQLite no tiene tipo decimal y convertiría a coma flotante. Se guardan como enteros en diezmilésimas
  (12,34 € → 123400) y en Python son `Decimal`. Las sumas en SQL son exactas. Un `float`, o más de 4 decimales, da error en
  vez de redondearse en silencio.
- **Signo.** Negativo sale, positivo entra. El tipo (`expense`, `income`, `transfer`, `card_payment`, `savings`,
  `cash_withdrawal`, `refund`) decide si cuenta como gasto o ingreso.
- **Tarjetas de crédito.** La compra se guarda con su tarjeta y es el gasto. El cargo mensual en la cuenta es `card_payment` y no
  cuenta. `transfers` une ambos, con el periodo liquidado si el banco no da la contrapartida.
- **Prorrateo.** El alquiler anual es un único movimiento de 12.000 € con un periodo (`accrual_start`, `accrual_end`). El gasto
  normalizado se calcula a partir de él; no se crean movimientos ficticios.
- **Gasto compartido.** Un único movimiento con filas de porcentaje en `transaction_shares`. Que sumen 100 lo comprobará el
  servicio de la Fase 4, porque una restricción de SQLite no puede mirar varias filas.
- **Vencido.** No se guarda: es un pago pendiente cuya fecha ya pasó. Guardarlo exigiría actualizarlo cada día.
- **Presupuestos con vigencia.** Cambiar un presupuesto cierra el anterior y crea otro, de modo que los meses pasados se siguen
  comparando con el que tenían.
- **Saldo tras el movimiento** (`balance_after`), si el extracto lo trae. Es la mejor prueba para distinguir dos cafés idénticos
  del mismo día de un duplicado, y sirve para comprobar que no falta ninguna fila.
- **IBAN.** Se guarda una huella SHA-256, para reconocer la cuenta de un extracto, y los 4 últimos dígitos. La huella no es un
  cifrado fuerte (un IBAN se puede adivinar por fuerza bruta): reduce la exposición, no la elimina.

## 5. Sistema de importación

Histórica y mensual comparten el mismo proceso. Cambian el valor de `import_batches.mode` y lo que se presenta en pantalla.

```
Archivos ─► SHA-256 ─► lector ─► perfil bancario ─► normalizar ─► staged_transactions
                                                                         │
                              duplicados, transferencias, categorías ◄───┘
                                                                         │
                         revisión del usuario ─► confirmar ─► transactions (una sola transacción SQL)
```

Estados del lote: `review → confirmed` o `cancelled`. Los archivos se leen en memoria y se guardan de una vez, ya listos para
revisar; por eso `reading` y `failed` no se usan. Solo puede haber una importación sin terminar.

- **Sin PDF**, por decisión del usuario. Se leen xlsx, xls, ods, csv y txt; el formato se reconoce por el contenido, porque muchos
  «.xls» de banco son en realidad HTML.
- **Cuenta.** Se reconoce por el IBAN o la terminación de tarjeta escritos *antes* de la tabla. Solo se importa sin preguntar si
  además ya se confirmó antes ese formato para esa cuenta.
- **Columnas.** Solo se reconocen nombres exactos conocidos; el resto lo asigna el usuario. Si las fechas o los decimales se
  pueden leer de dos maneras, se avisa.
- **Cuadre de saldos.** Saldo anterior + importe = saldo. Los saltos se señalan con su fila.
- **Tipo.** Por el signo: gasto o ingreso. Transferencias y pagos de tarjeta se marcan a mano hasta la Fase 4.
- **Cierre inesperado.** Las filas revisadas están en `staged_transactions`, así que al volver a abrir se puede continuar o
  cancelar. La confirmación es una sola transacción: se guarda entera o no se guarda nada.
- **Mensual.** Solo se compara con los movimientos de esa cuenta en las fechas del extracto, ampliadas unos días. El histórico no
  se vuelve a procesar.

### Duplicados

La huella (`fingerprint`) combina cuenta (o tarjeta de crédito), fecha, importe y concepto normalizado, tal como venían en el documento: si
luego se corrigen, se sigue reconociendo. **No es única**: dos compras idénticas el
mismo día son legítimas. Por eso se compara *cuántas* hay: si el extracto trae 2 y la base tiene 1, una es duplicada y la otra nueva.

| Resultado | Cuándo |
|---|---|
| Confirmado | Mismo identificador bancario, cuenta e importe; o misma huella y mismo saldo posterior; o misma huella en un día cubierto por completo por ambos documentos |
| Posible | Misma huella en el primer o último día de un extracto, sin saldo; mismo importe con pocos días de diferencia y concepto parecido; o coincide con un gasto manual o un pago previsto |
| Nuevo | El resto |

- Si el saldo inicial de un extracto es el final del anterior, son consecutivos y no se buscan repetidos entre ellos.
- Un duplicado confirmado no crea movimiento, pero añade el documento a `transaction_sources`.
- Un posible duplicado siempre lo decide el usuario, viendo ambos.
- Si el banco cambió la fecha contable o el texto, se propone como **actualización** del movimiento existente.

## 5 bis. Clasificación

`classify_pending()` solo toca lo que está sin clasificar. Orden: reglas del usuario, aprendidas, categoría habitual del
establecimiento, reglas de partida, respuestas de la IA guardadas. Dentro de cada grupo: exacta, establecimiento, palabra (la más
larga) y expresión regular. Nada cambia lo que ha decidido el usuario.

- **Clave del concepto** (`concept_key`): el concepto sin números ni prefijos del banco. «COMPRA TARJ 5402 BAR SOL 12» y «BAR SOL 7»
  son lo mismo, así que se pregunta una vez y se aprende una regla exacta. Los genéricos («BIZUM») no se aprenden.
- **Amazon y similares** se reconocen como establecimiento, pero sin categoría: venden de todo y elegir sería inventar.
- **IA.** `anonymize()` decide qué puede salir, y devuelve `None` si nada. La red va en otro hilo; la base, siempre en el principal.
  Cada respuesta se guarda en `ai_classification_cache` y no se vuelve a preguntar mientras no cambien las categorías activas.
  Por debajo de la seguridad mínima (80 %) queda ambigua y como sugerencia: decide el usuario.
- **Clave de API** en el Administrador de credenciales, nunca en la base, las copias ni los registros.

## 5 ter. Motor financiero

`FinanceService.ledger()` lee los movimientos y los pasa a la moneda principal. `facts()` los convierte en «hechos» (mes, flujo,
importe, categoría, comercio). Todo informe suma hechos, así que pantallas y Excel no pueden dar cifras distintas.

| Tipo | Cuenta como |
|---|---|
| Gasto | Gasto |
| Reembolso | Gasto negativo, en la fecha del reembolso y con la categoría de la compra |
| Ingreso | Ingreso |
| Ahorro | Traspaso a ahorro. Una vez por operación, aunque se vean las dos cuentas |
| Retirada de efectivo | Efectivo. Ni gasto ni ingreso |
| Transferencia interna, pago de tarjeta | Nada |

- **Vínculos.** Se confirma solo si hay una única pareja posible, en 3 días, y ambos textos indican traspaso. Un rechazo se
  recuerda. Cambiar el tipo a mano o anular deshace el vínculo.
- **Prorrateo.** Meses completos: partes iguales. Si no, por días. El último céntimo siempre cuadra (`split`).
- **Conjunto.** A partes iguales entre los titulares de la cuenta; si tiene uno solo, entre todas las personas activas.
- **Recurrentes.** Los pagos previstos se generan a 13 meses vista. Se enlazan solos si coinciden importe (±2 %, o ±35 % si es
  aproximado), fecha (±12 días) y nombre o comercio, y solo hay un candidato. El movimiento hereda el periodo a prorratear.
- **Tipos de cambio** escritos por el usuario: el último anterior a la fecha del movimiento.

## 5 quáter. Análisis

- `FinanceService.snapshot()` lee de una vez lo que necesita cualquier informe. Pantallas, panel y Excel parten de él.
- **Meses con datos:** los que tienen algún movimiento. Las medias se dividen entre ellos, y «meses equivalentes» son los que
  tienen datos en los dos años. No se puede saber si un mes está importado a medias.
- **Variación** sin porcentaje («—») si antes no había gasto.
- **Presupuestos.** Uno por categoría, persona y periodo. Cambiarlo cierra el anterior al empezar el mes (o año) en curso. Una
  categoría incluye sus subcategorías. En uno anual cuenta todo el año.
- **Calendario.** «Vencido», «pendiente» (30 días) y «previsto» se calculan al mirar. Un pago hecho a mano crea su movimiento; si
  después llega el del banco, la importación lo señala como posible duplicado.

## 5 quinquies. Informes

- `services/reports.py` lee todo una vez (`ReportData`, sin idioma). `content.py` lo pone en palabras en cada idioma y
  `workbook.py` lo escribe. Al salir del mismo objeto y ordenarse por importe, fecha o identificador (nunca por el texto), los
  tres archivos tienen la misma cifra en la misma celda; una prueba lo compara celda a celda.
- Las celdas llevan valores, no fórmulas: el prorrateo y el reparto no se pueden expresar de forma legible, y un archivo
  escrito por programa no guarda el resultado de sus fórmulas, así que en Drive o en el móvil se vería vacío.
- Todo texto se escribe como texto: un concepto que empiece por «=» no se convierte en fórmula.
- Sustitución: se escriben los tres aparte, se comprueba que ninguno esté abierto, se copian los anteriores y se cambian.
- Escribir va en otro hilo (`ui/background.py`); leer y guardar en la base, siempre en el de la interfaz.

## 5 sexies. Panel

- `ui/dashboard/`: `charts.py` dibuja con QPainter (Qt Charts pesa mucho y no hace falta), `cards.py` son las tarjetas y
  `page.py` reparte los datos. Los cálculos son los de `finance`; el panel no tiene cifras propias.
- Los datos se leen al entrar. Cambiar un filtro recalcula en memoria.
- Un mes sin movimientos queda en blanco, no a cero. Las variaciones comparan solo meses con datos en ambos años.
- Los colores son fijos por significado (ingreso, gasto, ahorro, año anterior), nunca por posición, y siempre hay texto.

## 5 septies. Google Drive

- Biblioteca estándar, sin los paquetes de Google: son seis llamadas y evita unas cuantas dependencias.
- Permiso `drive.file`, PKCE, `state` aleatorio y respuesta en `127.0.0.1` con un puerto libre. El permiso duradero va al
  Administrador de credenciales; el temporal, solo en memoria.
- Antes de subir se compara la versión de Drive (`headRevisionId`) con la que dejó el programa. Si no coincide, no se sustituye y
  se pregunta. Drive no ofrece una escritura condicional: queda un margen de segundos entre comprobar y subir. Si coincidieran
  dos cambios en él, el anterior sigue en el historial de versiones de Drive.
- Lo creado lleva una marca privada (`appProperties`). Si se pierde la referencia local, se reconoce y no se duplica.
- Un Excel modificado a mano en el ordenador no se sube.
- Solo se reintenta lo que se puede repetir sin duplicar.

## 5 octies. Instalador y manual

- PyInstaller en modo carpeta e Inno Setup por usuario, sin administrador. El instalador no se crea si el programa empaquetado no
  supera `--self-check` (`pfm/selfcheck.py`): importa, genera los Excel, restaura una copia y abre todas las páginas en los tres
  idiomas, en una carpeta temporal y sin las variables del entorno de desarrollo.
- Desinstalar no borra los datos.
- El manual tiene una sola fuente por idioma. Una prueba comprueba que esté al día, que existan sus imágenes y que los tres idiomas
  tengan la misma estructura.
- Medido con 12.000 movimientos (unos diez años): las páginas abren en 4 s o menos; escribir los tres Excel tarda alrededor de un
  minuto, en segundo plano.

## 6. Riesgos técnicos

| Riesgo | Medida |
|---|---|
| Los PDF bancarios no tienen un formato común y cambian sin aviso | Perfiles por banco. Cuadrar saldo inicial + movimientos = saldo final. Recomendar CSV o Excel si el banco los ofrece |
| El OCR confunde cifras (1/7, 3/8) | Todo lo leído por OCR queda marcado para revisar y no se confirma en bloque |
| `1.234,56` frente a `1,234.56`; `03/04` frente a `04/03` | El formato pertenece al perfil bancario; si es ambiguo, se pregunta |
| Conceptos con datos personales (Bizum, transferencias) hacia la IA | Anonimizar antes de enviar. Las transferencias entre personas no se envían |
| Migración fallida | Copia previa, transacción única y comprobación de claves foráneas antes de confirmar |
| Avería del disco | Las copias automáticas están en el mismo disco. Hay que usar «Guardar copia en…» hacia un disco externo |
| La base no está cifrada | Quien acceda a tu sesión de Windows puede leerla. Ver mejoras |
| Python 3.14 es reciente | Las dependencias de la Fase 1 funcionan. Las de cada fase se comprobarán al empezarla |
| Licencia AGPL de PyMuPDF | Sin problema para uso propio. Obliga a publicar el código si se distribuye el programa |
| Dos personas editando los Excel en Drive | Los Excel son de solo salida: lo que se escriba en ellos se perderá al actualizarlos |

## 7. Mejoras propuestas (no implementadas)

1. ~~Cuadre de saldos al importar.~~ Hecho en la Fase 2.
2. **Dividir una compra en varias categorías** (un ticket de Amazon con ropa y electrónica). Requiere una tabla más.
3. **Cifrado de la base** con SQLCipher. Si se pierde la contraseña, se pierden los datos.
4. **Unir a dos personas en dos ordenadores** queda fuera del diseño: la base es local y de un solo equipo. Tu pareja verá los informes.

## 8. Reglas permanentes

- El esquema solo cambia con migraciones nuevas; las publicadas no se editan.
- Los cambios de datos auditados pasan por la sesión ORM. Las operaciones masivas (`update()`, `delete()`) no dejan registro.
- Dividir y repartir importes se hace en Python con `Decimal`, nunca en SQL.
- Los registros (`logs/`) no contienen conceptos ni importes.

## 9. Decisiones validadas por el usuario

1. La compra con tarjeta de crédito cuenta como gasto **en la fecha de la compra**, no en la del cargo mensual.
2. Los movimientos importados se anulan, pero no se borran.
3. He añadido una categoría **Ingresos** (nómina, prestaciones, intereses, otros), que no estaba en tu lista.
4. El tercer Excel figura como `Finanzen_ZH.xlsx`, pero *Finanzen* es alemán. Se llamará `Finances_ZH.xlsx`.
5. Los extractos se importan en Excel; no hace falta PDF.
