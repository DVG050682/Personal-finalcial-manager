# Personal Finance Manager

Aplicación de escritorio para Windows que reunirá los gastos e ingresos de la familia en una base de datos local.

**Versión 0.8.0.0 · Fase 8 de 9 (Google Drive) · pendiente de probar con extractos reales.**

## Ejecutar

En PowerShell, dentro de esta carpeta (probado con Python 3.14):

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python main.py

Para probar sin tocar tus datos, usa otra carpeta:

    $env:PFM_DATA_DIR = "$env:TEMP\pfm-prueba"; .venv\Scripts\python main.py

## Importar extractos

1. En «Personas y cuentas», añade la cuenta con su IBAN: así el programa reconoce de cuál es cada extracto.
2. En «Importar», elige uno o varios archivos (xlsx, xls, csv, ods o txt). PDF no.
3. La primera vez, comprueba en la muestra la cuenta, las columnas, las fechas y los importes. El formato se recuerda.
4. Revisa la tabla. En amarillo, lo que tienes que decidir; en gris, lo que no se importará.
5. Confirma. Antes se hace una copia de seguridad: restaurarla deshace la importación.

Nada se guarda como movimiento hasta que confirmas. Si cierras a medias, la revisión sigue ahí al volver.

## Clasificar

1. Las reglas locales clasifican los comercios conocidos (Mercadona, Repsol, Netflix…) al importar, sin conexión.
2. Lo demás espera en «Por clasificar». Eliges la categoría una vez y se recuerda. Nunca se muestra el importe.
3. En «Categorías» puedes cambiar categorías, reglas y establecimientos.

La IA es opcional, está apagada y cuesta dinero según el uso (cuenta de Anthropic propia). Para usarla, crea una clave en
[platform.claude.com](https://platform.claude.com) e introdúcela en «Configuración». Se guarda en el Administrador de
credenciales de Windows. Solo se envía el nombre del comercio sin números, por ejemplo `BAR PEPITO MADRID`, y la lista de
categorías. Los conceptos de transferencias, Bizum, nóminas y otros que suelen llevar nombres no se envían. Un nombre de persona
en otro tipo de concepto podría pasar el filtro: antes de una consulta manual se ve lo que se enviará; tras importar es automática.
Opus 5.6 exige que Anthropic conserve las consultas 30 días.

## Que las cifras sean ciertas

- **Traspasos y tarjetas.** Mover dinero entre tus cuentas o pagar la tarjeta no es gastar. Lo inequívoco se vincula solo; lo
  dudoso espera en «Vínculos» y, hasta que decidas, cuenta como gasto e ingreso.
- **Pago de la tarjeta.** Solo deja de contar cuando están importadas las compras de esa tarjeta. Si no, el gasto desaparecería.
- **Efectivo.** Sacar dinero del cajero no es un gasto: anota a mano lo que pagues con él.
- **Real y normalizado.** Un alquiler anual de 12.000 € es un gasto real de 12.000 € en enero y uno normalizado de 1.000 € al mes.
- **Familia.** Cada movimiento es de una persona, conjunto o compartido por porcentajes. Sigue siendo uno solo.
- **Otras monedas.** Solo se suman si añades su cambio en «Configuración»; si falta, se avisa.

## Informes en Excel

`Finanzas_ES.xlsx`, `Finances_EN.xlsx` y `Finances_ZH.xlsx` se actualizan al confirmar una importación o desde «Informes de Excel».
Cada vez se rehacen enteros, con todo el historial; los 10 juegos anteriores quedan en la subcarpeta `Anteriores`.
Son de solo salida: lo que se escriba en ellos se pierde. Si uno está abierto en Excel, no se cambia ninguno y se avisa.

## Google Drive (opcional)

Sube los tres Excel a una carpeta de tu Drive y permite compartirla en modo lectura. La base y los extractos no se suben nunca.
Google exige credenciales propias, que se crean gratis una sola vez en [console.cloud.google.com](https://console.cloud.google.com):

1. Crea un proyecto y activa «Google Drive API».
2. En «Google Auth platform», rellena la pantalla de consentimiento con público «External».
3. En «Audience», pulsa «Publish app». Si se queda en «Testing», Google caduca el permiso cada 7 días.
4. En «Clients», crea uno de tipo «Desktop app» y descarga su archivo JSON.
5. En el programa, «Google Drive» → «Cargar credenciales…» → «Conectar cuenta».

El programa pide solo el permiso `drive.file`: ve los archivos que crea, no el resto de tu Drive. Por eso la carpeta la crea él; después
puedes moverla. Si alguien cambia un informe en Drive, se pregunta antes de sustituirlo. Las credenciales y el permiso se guardan
en el Administrador de credenciales de Windows.

## Qué hace hoy

- Importa extractos de varios bancos, cuentas y meses a la vez, detecta los repetidos y comprueba que cuadre el saldo.
- Panel con las cifras del mes y del año, gráficos, presupuestos, próximos pagos y gasto por persona. Pulsa un mes o una
  categoría para ver su detalle; cada gráfico se puede ver también como tabla.
- Consulta de los movimientos guardados, con el documento del que salió cada uno, y cambio de su categoría.
- Movimientos manuales, corrección de tipo, categoría, reparto y periodo, y anulación recuperable.
- Gastos recurrentes, con sugerencias a partir de lo que ya se repite, enlazados con su pago real.
- Análisis de la familia o de cada persona: resumen del año, comparación entre años, una categoría año a año y establecimientos.
  Si un año está incompleto, se avisa y se comparan solo los meses equivalentes.
- Presupuestos mensuales y anuales, con avisos al 70, 90 y 100 % (o los que elijas).
- Calendario de pagos a 30, 60 y 90 días, con lo vencido. Lo previsto nunca suma como gasto.
- Tres Excel con los mismos datos (español, inglés y chino): resúmenes, listados, presupuestos, calendario y gráficos.
- Clasificación por reglas, por lo aprendido de ti y, si la activas, por IA.
- Personas, cuentas (también conjuntas y de efectivo) y tarjetas: añadir, editar, activar y desactivar.
- Categorías propias, además de las iniciales en los tres idiomas.
- Copias de seguridad: una automática al día, manuales, en otro disco, y restauración.
- Español, inglés y chino simplificado. Cambia al momento en Configuración.
- Si la base está dañada al arrancar, ofrece restaurar la última copia y conserva el archivo dañado.

La IA y Google Drive se han probado con respuestas simuladas, no con una clave ni una cuenta reales.
Las traducciones al inglés y al chino no las ha revisado una persona que hable esos idiomas.

## Dónde están los datos

En `%LOCALAPPDATA%\PersonalFinanceManager`: `finance.sqlite`, `backups\` y `logs\`.
Nada sale del ordenador, salvo lo descrito arriba si activas la IA o Google Drive. La base **no está cifrada**: la protege tu sesión de Windows.
Del IBAN se guardan una huella y los 4 últimos dígitos; de las tarjetas, solo los 4 últimos.

## Pruebas

    .venv\Scripts\python -m pip install -r requirements-dev.txt
    .venv\Scripts\python -m pytest

## Desarrollo

Diseño, decisiones y riesgos: [docs/DISENO.md](docs/DISENO.md).

Para cambiar el esquema, modifica los modelos y crea una migración. Revísala antes de usarla y no edites las ya publicadas:

    .venv\Scripts\python -m pfm.db.new_migration 0002 "descripcion"

| Fase | Contenido | Estado |
|---|---|---|
| 1 | Arquitectura y base de datos | Hecha y validada |
| 2 | Importación | Hecha; probada solo con extractos inventados |
| 3 | Clasificación | Hecha; IA sin probar con el servicio real |
| 4 | Motor financiero | Hecha |
| 5 | Análisis | Hecha |
| 6 | Excel | Hecha; abierta sin errores en Excel 2007 |
| 7 | Panel visual | Hecha |
| 8 | Google Drive | Hecha; sin probar con una cuenta real |
| 9 | Pruebas finales e instalador | |
