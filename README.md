# Personal Finance Manager

Aplicación de escritorio para Windows que reunirá los gastos e ingresos de la familia en una base de datos local.

**Versión 0.3.0.0 · Fase 3 de 9 (clasificación) · pendiente de probar con extractos reales.**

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

## Qué hace hoy

- Importa extractos de varios bancos, cuentas y meses a la vez, detecta los repetidos y comprueba que cuadre el saldo.
- Consulta de los movimientos guardados, con el documento del que salió cada uno, y cambio de su categoría.
- Clasificación por reglas, por lo aprendido de ti y, si la activas, por IA.
- Personas, cuentas (también conjuntas y de efectivo) y tarjetas: añadir, editar, activar y desactivar.
- Categorías propias, además de las iniciales en los tres idiomas.
- Copias de seguridad: una automática al día, manuales, en otro disco, y restauración.
- Español, inglés y chino simplificado. Cambia al momento en Configuración.
- Si la base está dañada al arrancar, ofrece restaurar la última copia y conserva el archivo dañado.

Aún no reconoce transferencias ni pagos de tarjeta (Fase 4): se marcan a mano en la revisión.
Por ahora, de un movimiento ya guardado solo se puede cambiar la categoría.
La IA se ha probado con respuestas simuladas, no con una clave real.
Las traducciones al inglés y al chino no las ha revisado una persona que hable esos idiomas.

## Dónde están los datos

En `%LOCALAPPDATA%\PersonalFinanceManager`: `finance.sqlite`, `backups\` y `logs\`.
Nada sale del ordenador, salvo lo descrito arriba si activas la IA. La base **no está cifrada**: la protege tu sesión de Windows.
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
| 4 | Motor financiero | |
| 5 | Análisis | |
| 6 | Excel | |
| 7 | Panel visual | |
| 8 | Google Drive | |
| 9 | Pruebas finales e instalador | |
