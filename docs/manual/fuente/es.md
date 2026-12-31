# Manual de Personal Finance Manager

Versión 1.0.0.0 · [English](en.html) · [简体中文](zh.html)

Este programa reúne los gastos y los ingresos de tu familia en tu propio ordenador. Lee los extractos de tus bancos, los clasifica y te enseña en qué se va el dinero. Las capturas son de una familia inventada.

## 1. Lo esencial

- **Tus datos son tuyos.** Están en tu ordenador. Solo sale algo si activas la IA (apartado 6) o Google Drive (apartado 13).
- **Nada se guarda sin que lo veas.** Cada importación se revisa antes de confirmarla, y antes se hace una copia.
- **Nada se borra.** Lo que ya no sirve se anula o se desactiva, y se puede recuperar.
- **Nada se inventa.** Lo que el programa no sabe, lo pregunta o lo deja como «sin clasificar».

### La rutina de cada mes

1. Descarga los extractos de tus bancos y tarjetas, en Excel o CSV.
2. Impórtalos, revisa la tabla y confirma (apartado 4).
3. Clasifica los conceptos nuevos (apartado 6).
4. Mira si hay vínculos por confirmar (apartado 8).
5. Consulta el panel (apartado 11). Los Excel se actualizan solos.

## 2. Instalar

1. Abre `PersonalFinanceManager-1.0.0.0-instalador.exe`. Funciona en Windows 10 (1809 o posterior) y 11, de 64 bits. No pide permisos de administrador.
2. El instalador no está firmado, así que Windows puede avisar de que no reconoce al autor. Si lo has descargado de la página del proyecto, pulsa «Más información» y «Ejecutar de todas formas».
3. Para actualizar, instala la versión nueva encima. Tus datos se conservan y, si hace falta adaptarlos, antes se hace una copia.
4. Para quitarlo, usa «Aplicaciones» en la configuración de Windows. Tus datos no se borran.

El idioma se cambia en [[nav.settings]], y al momento.

## 3. Primeros pasos

![Pantalla de inicio](img/es/inicio.png)

[[nav.home]] muestra lo que falta por hacer. Todo empieza en [[nav.accounts]]:

1. En la pestaña [[accounts.tab_people]], añade a cada persona de la familia.
2. En [[accounts.tab_accounts]], añade tus cuentas. Una cuenta con varios titulares es conjunta: sus gastos se reparten entre ellos.
3. En [[accounts.tab_cards]], añade las tarjetas y la cuenta en la que se cargan.

![Personas y cuentas](img/es/cuentas.png)

Escribe el IBAN de cada cuenta: sirve para reconocer sus extractos. No se guarda entero, solo una huella y los 4 últimos dígitos. De las tarjetas, solo los 4 últimos.

Si pagas cosas en metálico, crea también una cuenta de tipo [[account_type.cash]].

## 4. Importar extractos

Sirven los archivos xlsx, xls, csv, ods y txt de cualquier banco. Los PDF no: descarga el extracto en Excel o CSV.

1. En [[nav.import]], pulsa [[import.choose]] y elige uno o varios archivos. Pueden ser de varios bancos y meses a la vez.
2. La primera vez que ve un formato, el programa enseña cómo lo ha entendido:

![Formato del extracto](img/es/formato.png)

Comprueba en la muestra la cuenta, las fechas, los conceptos y los importes. Si algo no cuadra, cambia la columna o el formato. En algunas tarjetas las compras vienen en positivo: marca [[setup.invert]]. Al pulsar [[common.save]], el formato se recuerda y no se vuelve a preguntar.

3. Revisa la tabla:

![Revisión de la importación](img/es/revision.png)

| Color | Significado |
|---|---|
| Blanco | Movimiento nuevo. Se importará. |
| Amarillo | Tienes que decidir: puede ser un duplicado o le falta un dato. |
| Gris | Ya estaba guardado. No se importará. |

En las filas amarillas, corrige el dato en la propia tabla o elige [[review.import]] o [[review.skip]]. También puedes cambiar el tipo, la categoría o la cuenta de varias filas a la vez.

4. Pulsa [[review.confirm]]. Antes se hace una copia de seguridad: restaurarla deshace la importación entera.

Puedes importar extractos que se solapan: los movimientos repetidos se reconocen. Si cierras a medias, la revisión sigue ahí al volver.

Si aparece un aviso de que **el saldo no cuadra**, puede faltar un movimiento entre dos filas o haberse leído mal alguno. Compáralo con la web del banco.

## 5. Los tipos de movimiento

El tipo decide si algo cuenta como gasto. Se cambia en [[nav.movements]].

| Tipo | ¿Cuenta? | Ejemplo |
|---|---|---|
| [[transaction_type.expense]] | Sí, como gasto | La compra |
| [[transaction_type.income]] | Sí, como ingreso | La nómina |
| [[transaction_type.refund]] | Resta del gasto | Una devolución de ropa |
| [[transaction_type.transfer]] | No | De una cuenta tuya a otra |
| [[transaction_type.card_payment]] | No | El cargo mensual de la Visa |
| [[transaction_type.savings]] | No, se ve aparte | Traspaso a la cuenta de ahorro |
| [[transaction_type.cash_withdrawal]] | No, se ve aparte | Sacar dinero del cajero |

**La tarjeta de crédito** cuenta el día de cada compra, no el día en que el banco cobra el total. Para eso hay que importar también el extracto de la tarjeta. Si no lo importas, el cargo mensual cuenta como gasto, para que no desaparezca.

**El efectivo**: sacar dinero no es gastarlo. Anota a mano lo que pagues con él.

## 6. Clasificar

Los comercios conocidos se clasifican solos. El resto espera en [[nav.classify]]:

![Conceptos por clasificar](img/es/clasificar.png)

Pulsa [[classify.ask]] y elige una categoría para cada concepto. Se recuerda para los próximos. No se muestra el importe, a propósito: puede clasificar otra persona sin ver cuánto se gastó. Si no sabes qué es, pulsa [[classify.unknown]].

### Clasificar con IA (opcional)

Está apagada. Necesita una cuenta de Anthropic, que se paga aparte según el uso.

1. Crea una clave en [platform.claude.com](https://platform.claude.com).
2. En [[nav.settings]], marca [[settings.ai_enable]], pega la clave en [[settings.ai_key]] y pulsa [[common.save]].

Solo se envía el nombre del comercio, sin números, y la lista de categorías. Nunca importes, saldos, fechas, cuentas, tarjetas ni extractos. Las transferencias, los Bizum y las nóminas no se envían, porque suelen llevar nombres de personas. Aun así, un nombre en otro tipo de concepto podría pasar. Al pulsar [[classify.ai]] ves los textos antes de enviarlos; después de importar, la consulta es automática.

### Categorías, reglas y establecimientos

![Categorías](img/es/categorias.png)

En [[nav.categories]] puedes crear las tuyas. En [[categories.tab_rules]] están las reglas; las tuyas mandan sobre las demás y nunca cambian lo que has clasificado a mano. En [[categories.tab_merchants]] se juntan los distintos nombres con los que el banco llama a una misma tienda.

## 7. Movimientos

![Movimientos](img/es/movimientos.png)

Busca por concepto y filtra por año, cuenta o tipo. Puedes elegir varios a la vez. La fecha, el concepto y el importe que vienen del banco no se pueden cambiar; el resto, sí.

- [[movements.add]]: para lo que no sale en ningún extracto, como un pago en metálico.
- [[movements.set_owner]]: dice de quién es el gasto. Puede ser de una persona, conjunto a partes iguales o compartido por porcentajes.
- [[movements.void]]: deja de contar, pero se conserva. Marca [[movements.show_voided]] y pulsa [[movements.unvoid]] para recuperarlo.

### Pagos que cubren varios meses

![Un pago repartido entre meses](img/es/movimiento.png)

Para un seguro anual o un alquiler trimestral, edita el movimiento, marca [[movement.period]] y pon las fechas que cubre. Así hay dos maneras de verlo:

- **Gasto real**: el pago entero, el día en que se hizo. 240 € en noviembre.
- **Gasto normalizado**: repartido entre los meses que cubre. 20 € al mes durante un año.

## 8. Vínculos

![Vínculos por confirmar](img/es/vinculos.png)

Cuando pasas dinero de una cuenta tuya a otra, el banco lo apunta dos veces: sale de una y entra en la otra. El programa une los dos apuntes para que no cuenten como gasto e ingreso. Lo claro se une solo. Lo dudoso espera en [[nav.links]]: elige [[links.confirm]] o [[links.reject]]. Hasta que lo decidas, cuenta como gasto e ingreso.

## 9. Pagos

![Calendario de pagos](img/es/calendario.png)

En la pestaña [[payments.tab_calendar]] está lo que toca pagar en 30, 60 o 90 días, y lo vencido. Un pago previsto no cuenta como gasto hasta que se paga.

![Gastos recurrentes](img/es/recurrentes.png)

En [[payments.tab_recurring]] se apuntan los que se repiten: suscripciones, alquiler, seguros. Pulsa [[recurring.find]] y el programa propone los que ya ve repetidos. Cuando importas el cargo real, se une con el previsto. Si lo pagaste de otra manera, usa [[calendar.pay]].

![Añadir un gasto recurrente](img/es/recurrente.png)

## 10. Presupuestos

![Presupuestos](img/es/presupuestos.png)

Pulsa [[budgets.add]] y elige qué limitas (todo o una categoría), de quién, si es mensual o anual y cuánto. Avisa al llegar al 70, 90 y 100 %, o a los porcentajes que escribas. Una categoría incluye sus subcategorías. Si lo cambias, los meses pasados conservan el que tenían.

![Añadir un presupuesto](img/es/presupuesto.png)

## 11. Panel

![Panel](img/es/panel.png)

Arriba están las cifras del mes y del año; debajo, los gráficos. Las comparaciones usan siempre los mismos meses, así que un año a medias no parece más barato. Un mes sin datos queda en blanco: no es lo mismo que gastar cero.

- Los filtros de arriba cambian el mes, el año, la persona, la categoría y el tipo de gasto (real o normalizado).
- Pulsa un mes para elegirlo, o una categoría para ver qué hay dentro.
- Pasa el ratón por un gráfico para ver las cifras. [[dashboard.show_table]] las enseña en una tabla.

![Más gráficos](img/es/panel-detalle.png)

![Una sola categoría](img/es/panel-categoria.png)

El gasto por persona suma lo suyo y su parte de lo conjunto y compartido.

## 12. Análisis e informes de Excel

![Resumen del año](img/es/analisis.png)

En [[nav.analysis]] están las tablas: el resumen de cada año, la comparación entre dos años, una categoría año a año y los establecimientos. Si a un año le faltan meses, se avisa y se comparan solo los que tienen datos en ambos.

![Comparar dos años](img/es/comparar.png)

En [[nav.reports]] hay tres archivos con los mismos datos, uno por idioma: `Finanzas_ES.xlsx`, `Finances_EN.xlsx` y `Finances_ZH.xlsx`.

![Informes de Excel](img/es/informes.png)

Se rehacen al confirmar una importación, o con [[reports.update]]. Incluyen todo el historial, con una hoja de movimientos por año.

![Gráficos del Excel](img/es/excel.png)

- **No escribas en ellos**: lo que añadas se pierde en la siguiente actualización. Si quieres anotar algo, haz una copia con otro nombre.
- Si uno está abierto en Excel, no se puede actualizar. Ciérralo y repite.
- Los 10 juegos anteriores quedan en la subcarpeta `Anteriores`.

## 13. Google Drive (opcional)

![Google Drive](img/es/drive.png)

Sube los tres Excel a una carpeta de tu Drive, para verlos en el móvil o compartirlos. La base de datos y los extractos no se suben nunca.

Google pide unas credenciales propias. Se crean una sola vez, gratis (los nombres de los menús pueden cambiar):

1. Entra en [console.cloud.google.com](https://console.cloud.google.com) con tu cuenta y crea un proyecto.
2. Busca «Google Drive API» y actívala («Enable»).
3. Abre «Google Auth platform» y pulsa «Get started». Escribe un nombre y tu correo, y elige «External» como público.
4. En «Audience», pulsa «Publish app». Si la dejas en «Testing», el permiso caduca cada 7 días.
5. En «Clients», pulsa «Create client», elige «Desktop app» y descarga el archivo JSON.
6. En el programa, pulsa [[drive.load_client]] y elige ese archivo. Después, [[drive.connect]].
7. En el navegador, elige tu cuenta y acepta. Google puede avisar de que no ha verificado la aplicación: es la que acabas de crear tú. Entra en las opciones avanzadas para continuar.
8. De vuelta en el programa, pulsa [[drive.sync]]. Marca [[drive.auto]] si quieres que se suban solos.

Con [[drive.share]], otra persona puede ver la carpeta, pero no cambiar nada. Para dejar de compartirla, hazlo desde Drive.

Si alguien cambia un informe en Drive, el programa no lo sustituye sin preguntarte.

## 14. Copias de seguridad

![Copias de seguridad](img/es/copias.png)

Se hace una copia al día, y otra antes de cada importación, actualización o restauración. Están en el mismo disco, así que de vez en cuando pulsa [[backups.export]] y guarda una en un disco externo. **Las copias no están cifradas**: guárdalas en un sitio seguro.

- **Deshacer una importación**: elige la copia con el motivo [[backup_reason.import]] y pulsa [[backups.restore]]. Se pierde lo que hayas hecho después.
- **Pasar a otro ordenador**: guarda una copia, instala el programa en el nuevo y pulsa [[backups.restore_file]]. Las claves de la IA y de Google no van en la copia: hay que volver a ponerlas.
- Si los datos se dañan, el programa ofrece restaurar la última copia al arrancar y conserva el archivo dañado.

## 15. Configuración

![Configuración](img/es/configuracion.png)

La [[settings.currency]] es la de los informes. Si tienes cuentas en otras monedas, añade los cambios en [[settings.rates]]. Hasta entonces, esos movimientos no se suman, y se avisa.

![Tipos de cambio](img/es/cambios.png)

Tus datos están en `%LOCALAPPDATA%\PersonalFinanceManager`. **La base de datos no está cifrada**: la protege tu contraseña de Windows. Si compartes el ordenador, usa una cuenta de Windows para cada persona.

## 16. Si algo no va bien

| Qué pasa | Qué hacer |
|---|---|
| No lee un extracto | Descárgalo otra vez en Excel o CSV. Si tiene contraseña, quítasela en Excel. |
| Las fechas salen cambiadas | En la ventana del formato, cambia [[setup.date_order]]. |
| El gasto parece doble | Mira [[nav.links]]: puede haber un traspaso o un pago de tarjeta por confirmar. |
| Falta gasto de la tarjeta | Importa también el extracto de la tarjeta. |
| Un gasto está en otra categoría | En [[nav.movements]], elígelo y pulsa [[movements.set_category]]. |
| Un año parece más barato | Puede que le falten meses. Compáralo en [[analysis.tab_compare]]. |
| No se actualizan los Excel | Cierra los archivos si los tienes abiertos. |
| Google pide permiso cada semana | Falta el paso 4 del apartado 13. |
| Dice que ya está abierto | Búscalo en la barra de tareas. Si no aparece, reinicia el ordenador. |
| Error inesperado | El detalle está en la carpeta `logs`, dentro de la carpeta de datos. |

## 17. Lo que no hace

- No se conecta a tus bancos ni mueve dinero.
- No lee PDF.
- No funciona en dos ordenadores a la vez con los mismos datos.
- No sustituye a un asesor fiscal: los informes no son una declaración.
