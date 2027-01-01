# Personal Finance Manager

Aplicación de escritorio para Windows que reúne los gastos e ingresos de la familia en tu propio ordenador, a partir de los extractos
de tus bancos. En español, inglés y chino simplificado.

**Versión 1.0.0.0**

**Manual con capturas:** [Español](docs/manual/es.md) · [English](docs/manual/en.md) · [简体中文](docs/manual/zh.md). También se abre
desde el botón «Manual» del programa.

![Panel](docs/manual/img/es/panel.png)

## Instalar

Abre `PersonalFinanceManager-1.0.0.0-instalador.exe`. Funciona en Windows 10 (1809 o posterior) y 11 de 64 bits, sin permisos de
administrador ni Python. No está firmado, así que Windows puede avisar de que no reconoce al autor. Para crearlo tú, mira
[Crear el instalador](#crear-el-instalador).

## Sin comprobar todavía

- **Extractos reales.** Solo se ha probado con extractos inventados. En la primera importación, compara el resultado con tu banco.
- **IA y Google Drive.** Se han probado con respuestas simuladas, no con una clave ni una cuenta reales.
- **Traducciones.** El inglés y el chino no los ha revisado una persona que hable esos idiomas.

## Ejecutar desde el código

En PowerShell, dentro de esta carpeta (probado con Python 3.14):

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python main.py

Para probar sin tocar tus datos, usa otra carpeta:

    $env:PFM_DATA_DIR = "$env:TEMP\pfm-prueba"; .venv\Scripts\python main.py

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
Necesita unas credenciales de Google propias y gratuitas: los pasos están en el apartado 13 del manual. Pide solo el permiso
`drive.file`, que da acceso a los archivos que crea el programa y no al resto de tu Drive. Si alguien cambia un informe en Drive,
se pregunta antes de sustituirlo.

## Qué hace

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

### El manual

El texto está en `docs/manual/fuente`. `[[clave]]` se sustituye por el nombre que tiene ese botón en el programa.

    .venv\Scripts\python docs\manual\capturas.py   # imágenes, con datos inventados
    .venv\Scripts\python docs\manual\excel.py      # gráficos del informe; necesita Excel
    .venv\Scripts\python docs\manual\generar.py    # .md y .html

### Crear el instalador

Con [Inno Setup](https://jrsoftware.org/isdl.php) instalado:

    .venv\Scripts\python instalador\construir.py

Empaqueta el programa, lo comprueba ya empaquetado con datos inventados y, solo si todo va bien, deja el instalador en `dist\`.
El número de versión sale de `pfm/__init__.py`.

## Licencia

El código de este proyecto se publica con licencia [MIT](LICENSE). Los componentes de terceros conservan la suya:
PySide6 y Qt, por ejemplo, usan la LGPL 3.0. El instalador incluye sus textos en la carpeta `licencias`.
