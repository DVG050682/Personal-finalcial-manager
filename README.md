# Personal Finance Manager

Aplicación de escritorio para Windows que reunirá los gastos e ingresos de la familia en una base de datos local.

**Versión 0.2.0.0 · Fase 2 de 9 (importación de extractos) · pendiente de probar con extractos reales.**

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

## Qué hace hoy

- Importa extractos de varios bancos, cuentas y meses a la vez, detecta los repetidos y comprueba que cuadre el saldo.
- Consulta de los movimientos guardados, con el documento del que salió cada uno.

- Personas, cuentas (también conjuntas y de efectivo) y tarjetas: añadir, editar, activar y desactivar.
- Categorías iniciales en los tres idiomas, solo para consultar.
- Copias de seguridad: una automática al día, manuales, en otro disco, y restauración.
- Español, inglés y chino simplificado. Cambia al momento en Configuración.
- Si la base está dañada al arrancar, ofrece restaurar la última copia y conserva el archivo dañado.

Aún no clasifica solo (Fase 3) ni reconoce transferencias o pagos de tarjeta (Fase 4): se marcan a mano en la revisión.
Por ahora, un movimiento ya guardado no se puede editar.
Las traducciones al inglés y al chino no las ha revisado una persona que hable esos idiomas.

## Dónde están los datos

En `%LOCALAPPDATA%\PersonalFinanceManager`: `finance.sqlite`, `backups\` y `logs\`.
Nada sale del ordenador. La base **no está cifrada**: la protege tu sesión de Windows.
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
| 3 | Clasificación | |
| 4 | Motor financiero | |
| 5 | Análisis | |
| 6 | Excel | |
| 7 | Panel visual | |
| 8 | Google Drive | |
| 9 | Pruebas finales e instalador | |
