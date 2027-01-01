# Manual de administración

Guía del panel **NEBULA CLUB – CONTROL CENTRAL**, en `/super`. Solo lo abre quien tiene la clave de superadministrador.

## Antes de vender
1. Los precios se manejan por interno: la página comercial muestra los planes sin valores y con botón para cotizar. En **Planes** revisa los módulos y escribe tus precios; solo los ves tú y el propietario que tenga ese plan. Si quieres mostrarlos a todos, enciéndelo en **Ajustes** y marca cada plan como **Publicado**.
2. En **Ajustes** completa WhatsApp, correo, nombre legal y NIT. Sin nombre legal y correo, el formulario comercial queda cerrado.
3. En Railway agrega las claves de correo, de Nequi y, si quieres, de Wompi (ver "Claves en Railway").

## Incorporar un bar
1. En **Bares** toca **Incorporar nuevo bar**. Si llegó por la página comercial, usa **Convertir en bar** en **Solicitudes** y los datos se llenan solos.
2. Escribe los datos del bar, elige el plan y escribe el nombre del propietario.
3. Al guardar se crean el bar, su plan, sus módulos y la cuenta del propietario.
4. El propietario recibe un enlace por correo. Si el correo no está activo, el panel te muestra el enlace para enviarlo por WhatsApp. **No se vuelve a mostrar.**

Si el enlace venció, abre el propietario y toca **Enviar enlace de acceso**.

## Datos de acceso de un bar
En **Bares** toca **VER ACCESOS**. Ves usuario, propietario, correo y estado, y puedes copiarlos.

- La contraseña de un propietario nunca se puede ver: NEBULA solo guarda su huella.
- **Generar nueva contraseña temporal** crea una y la muestra **una sola vez**. Cópiala antes de cerrar.
- **Restablecer contraseña** hace lo mismo con una que escribas tú.
- Las dos piden tu contraseña de superadministrador, cierran las sesiones del propietario y lo obligan a crear la suya al entrar.
- Cada cambio queda en **Seguridad → Registro de cambios** con usuario, fecha e IP.

## Ventas de los bares
En **Ventas** ves lo que registró cada bar hoy, en la semana y en el mes. **Ver ventas** muestra el detalle con hora, empleado y anulaciones. Es solo consulta.

## Suscripciones
Abre el bar y usa **Plan y suscripción**:

- **Asignar o cambiar plan:** si estaba pagado, conserva la fecha.
- **Registrar pago manual:** para transferencias o efectivo que ya verificaste. Suma el período del plan.
- **Dar días:** agrega días sin registrar dinero.
- **Sin vencimiento:** cortesía con todos los módulos. Así quedaron los bares que ya existían.

## Vencimientos
Al vencer, el bar pasa a **Pendiente de pago** durante los días de plazo y luego a **Vencida**. Por defecto **no se suspende solo**: lo decides tú en el bar.

Si activas la suspensión automática en **Ajustes**, antes de suspender se consulta el estado real en Nequi y Wompi. Si no responden o hay un pago en proceso, no se suspende. Al aprobarse el pago, el bar vuelve solo. Un bar que suspendiste a mano no se reactiva con un pago.

## Recaudos
En **Recaudos** ves el total, lo de hoy y lo del mes, los pagos pendientes, las suscripciones vencidas, los próximos vencimientos y el historial con su comprobante. Lo pagado por Nequi o Wompi se confirma y renueva solo: no tienes que aprobar nada.

**Por revisar** es la excepción: el valor recibido no coincide o Nequi no dio una respuesta clara. Compáralo en tu cuenta de Nequi o Wompi antes de hacer algo. Si el dinero llegó, regístralo con **Registrar pago manual**.

Avisos al propietario: cuando faltan 5 días, cuando falta 1 día y al vencer. Salen por correo, si está activo, y en su portal. Las devoluciones se hacen en Wompi; si anulas un pago allá, aquí se descuenta el período.

## Seguridad
- **Seguridad** muestra ingresos fallidos, notificaciones de pago rechazadas y todos los cambios.
- Usa una clave de superadministrador larga, que no uses en otro lugar.
- Suspende de inmediato la cuenta de un propietario que ya no trabaje con el bar.

## Claves en Railway
Se agregan en el servicio, sección **Variables**. Nunca las pegues en chats.

- `BREVO_API_KEY` y `MAIL_FROM`: correos automáticos.
- `NEQUI_CLIENT_ID`, `NEQUI_CLIENT_SECRET`, `NEQUI_API_KEY`, `NEQUI_COMMERCE_CODE`, `NEQUI_ENV`, `NEQUI_TEST_BARS` y `NEQUI_WEBHOOK_SECRET`: cobro con Nequi. **Recaudos** te muestra cuáles faltan.
- `WOMPI_PUBLIC_KEY`, `WOMPI_PRIVATE_KEY`, `WOMPI_INTEGRITY_SECRET`, `WOMPI_EVENTS_SECRET`: pagos. Empieza con las claves de prueba (`pub_test_`).
- `PUBLIC_URL`: la dirección pública, por ejemplo `https://nebulaclub.com.co`.
- `COMMERCIAL_HOST`: dominios donde la portada es la página comercial, por ejemplo `nebulaclub.com.co,www.nebulaclub.com.co`.

En Wompi escribe como URL de eventos: tu dirección seguida de `/api/pagos/wompi`. Pruebas y producción tienen cada una la suya.

## Datos personales
Si alguien pide borrar sus datos: las solicitudes comerciales se borran en **Solicitudes** con **Borrar datos**. Para clientes de un bar, coordina con el propietario. Las consultas se responden en máximo 10 días hábiles y los reclamos en 15.

## Vendedores comerciales

1. En tu panel toca **Registrar y habilitar vendedores** (o la pestaña **Vendedores**) y luego **Registrar vendedor**. Con **Suspender** y **Habilitar** cortas o devuelves su acceso al instante. Entrégale su usuario y la contraseña temporal; al entrar crea la suya.
2. El vendedor entra por **Vendedores**, al pie de la pantalla principal. Solo ve sus propios bares, afiliaciones y comisiones.
3. Cuando registra una afiliación, crea el bar en NEBULA. Después elígelo en **Afiliaciones por aprobar** y aprueba.
4. La afiliación cuenta cuando ese bar tiene un pago aprobado. Las primeras 20 de cada vendedor no generan comisión.
5. En **Tabla de comisiones** escribes los tramos desde la 21. El último queda sin límite. Mientras no haya tabla, no se genera ninguna comisión.
6. Para pagar, abre al vendedor, marca las comisiones y registra el pago con su referencia. Un pago registrado no se cambia ni se borra.

## Gestión general de usuarios
En **Resumen** toca **GESTIÓN GENERAL DE USUARIOS**. Ahí están todas las cuentas: súper administrador, administradores, propietarios, empleados y vendedores.

- La portada tiene tres accesos (**MI NEGOCIO**, **EMPLEADOS** y **CLIENTES**) y, abajo en gris, **Súper administrador**. Cada uno deja pasar solo a su tipo de cuenta.
- Todos entran en `/entrar` con su correo y su contraseña, sin códigos ni enlaces. Cualquier otra página de acceso también sirve: NEBULA lleva a cada quien a su panel.
- Un correo es de una sola cuenta. Las cuentas antiguas sin correo entran con su usuario hasta que les asignes uno; búscalas con el filtro **Sin correo o con correo repetido**.
- En **Administrar** cambias datos, correo, permisos, tipo y bar; generas o asignas contraseñas; pides que la cambien al entrar; cierras sesiones; desbloqueas, desactivas o eliminas.
- **Mensajero** es un tipo de usuario: eliges su bar y entra por **EMPLEADOS** al POS de ese bar, solo a sus domicilios. En el filtro, **Empleado** también incluye a los mensajeros.
- Ocho fallos seguidos bloquean una cuenta quince minutos. La del súper administrador no se bloquea por cuenta, solo se frena la conexión que falla.
- **Cuentas nuevas por aprobar:** cualquiera puede llenar **CREAR NUEVA CUENTA** en `/cuenta`, pero no entra hasta que la apruebes. Tú eliges el tipo y el bar. Si es un dueño sin bar, usa **CREAR SU BAR**. A los empleados también los aprueba su propio bar, en **POS → Empleados**. Nadie puede registrarse como súper administrador.
- **Avisos de domicilios** (en **Ajustes**): cada cuántos minutos y cuántas veces se vuelve a avisar a los mensajeros si nadie acepta una solicitud.
- **Domicilios** (pestaña propia): cuántos ha pedido cada negocio, su **ESTADO DE PAGO** y el interruptor **AUTORIZAR DOMICILIOS**. Un negocio recibe pedidos desde casa y pide mensajeros solo con el interruptor encendido y el pago al día. Es el mismo permiso de la casilla **PERMITIR SOLICITAR DOMICILIOS** en **Bares → Administrar → Módulos**: cambias uno y cambia el otro. Ahí mismo, **PERMITIR VER CARTA** decide si los clientes de ese negocio ven la carta desde la mesa; sin carta, si los domicilios están encendidos, solo ven los productos al hacer un domicilio. Las dos casillas mandan: funcionan aunque **Carta y repetir tanda** esté apagado o el plan no lo incluya. Si después apagas ese módulo, la carta se oculta otra vez. Con la carta permitida, la página del negocio muestra **VER CARTA** sin registrarse. Apagado, el negocio deja de ver las opciones de domicilios en su portal y en su POS. También ves cuántos domicilios le pidieron sus clientes: solicitados, pendientes, aceptados y entregados. El pago lo cambias tú: no vence solo. Los negocios nuevos empiezan apagados. Lo que ya pidieron nunca se borra ni se detiene.
- **Colaboradores** (botón en **Resumen**): todas las personas de todos los bares por área, con foto, teléfono, bar, fecha de registro y estado. Busca por nombre y filtra por bar o estado. Es solo consulta; **Ver cuenta completa** abre la cuenta de siempre.
- **Autorregistro de empleados** (pestaña propia): generas un enlace o un QR, la persona llena sus datos y tú la apruebas o la rechazas en **Solicitudes de registro**. Vale el tipo, el rol y el bar que tú definas, no los que ella pidió. Quien no tiene correo entra con su usuario desde la página de su bar, no desde la portada. Al desactivar un enlace nadie más se registra con él; las cuentas ya aprobadas siguen igual.
- **Mi cuenta de súper administrador:** ahí creas tu correo y contraseña nuevos con tu contraseña actual. También puedes en `/cuenta` → **CAMBIAR MI CORREO O CONTRASEÑA**, que sirve para todas las cuentas.
- **Código de recuperación:** genéralo y guárdalo fuera del celular. Si olvidas tu contraseña, úsalo en `/cuenta` → **Olvidé mi contraseña**. Sin código, cambia SUPERADMIN_PASSWORD en Railway. El usuario de Railway (superadmin) siempre sirve.

## Cambiar el logo de un bar
- El de NEBULA CLUB BAR: **EDITAR PERFIL** en el Control Central, recuadro **Logo del bar**.
- El de otro bar: abre el bar y usa su **EDITAR PERFIL**, o el de su propietario o administrador.
- **Mi foto** o **Foto de perfil** es de la persona y no cambia el logo.

## Catálogo de productos
En **Catálogo** están las fichas que consultan todos los bares: nombre, presentación, categoría, marca y código de barras. El precio y las existencias los pone cada bar.

El catálogo crece solo con lo que los bares escanean y registran. **Registrados por bares** son fichas que ellos crearon; **Sin nombre**, códigos escaneados que nadie ha registrado. En **Ver ficha** aparece qué bar aportó cada nombre y precio (solo tú lo ves), y con **Retirar este aporte** un dato malo deja de contar para los demás sin tocar los productos de ese bar. Al guardar la ficha, queda fija y ya no depende de cómo la llamen los bares.

- **Verificado**: el nombre y el tamaño coincidieron con una fuente publicada. La ficha dice cuál.
- **Pendiente de verificación**: no se encontró el código o las fuentes dicen otra cosa, por ejemplo que es de un six pack. La ficha explica el motivo.
- Para resolver un pendiente, mira el empaque, abre **Revisar**, corrige el nombre o la presentación si hace falta, cambia el estado a **Verificado** y escribe con qué lo comprobaste. El código no se edita.
- Cuando un bar confirma un código pendiente mirando el empaque, vale solo para ese bar. Aquí ves cuál fue y con qué nombre lo registró.

## Editar perfiles
**EDITAR PERFIL**, arriba en el Control Central, cambia tu foto, nombre, teléfono, correo, usuario y contraseña. Se guarda solo la huella de la contraseña y se cierran tus otras sesiones.

- **Si la olvidas:** cambia `SUPERADMIN_PASSWORD` en Railway. Al cambiar la variable vuelve a mandar Railway, y el usuario vuelve a ser `superadmin` o el de `SUPERADMIN_USER`. Con la cuenta principal del primer bar pasa lo mismo con `ADMIN_PASSWORD`.
- **Otras cuentas:** el mismo botón está en cada bar, administrador, propietario y vendedor. No cambia contraseñas ni permisos: eso sigue en sus propios botones.
- **Empleados y clientes de un bar:** entra a su panel con **Entrar a su panel**.

## Archivar y eliminar bares

En **Bares** hay tres partes: **BARES ACTIVOS**, **BARES ARCHIVADOS** e **HISTORIAL DE BAJAS**. Toca **ELIMINAR / ARCHIVAR BAR** en el establecimiento.

- **Desactivar:** deja de funcionar por un tiempo. El propietario todavía puede entrar a pagar.
- **Archivar:** nadie de ese bar puede entrar y no recibe operaciones. Conserva ventas, inventario y reportes. Se recupera con **Reactivar**.
- **Eliminar definitivamente:** solo aparece en bares archivados que no guardan registros contables de los últimos 10 años (Ley 962 de 2005, artículo 28), sin suscripción pagada ni cuentas pendientes. Antes se guarda una copia en `/data/bajas`.
- El primer bar se puede archivar, pero no eliminar: su base sostiene la plataforma.

## Edición total de cuentas y establecimientos
En **Usuarios → GESTIÓN DE USUARIOS Y ESTABLECIMIENTOS** busca por establecimiento, propietario, correo o teléfono, y filtra por tipo, establecimiento, ciudad y estado. Abre una cuenta y toca **EDITAR INFORMACIÓN**: verás hasta seis pestañas, según el tipo de cuenta. El punto amarillo indica dónde hay cambios sin guardar.

- **El correo es el ingreso.** Al cambiarlo, la persona entra con el nuevo y con su misma contraseña. No se acepta un correo que ya use otra cuenta.
- **Contraseñas:** en Acceso y credenciales puedes generar una temporal, asignar una, pedir que la cambie al entrar, cerrar sesiones o desbloquear. Nunca se puede ver la actual.
- **Cambios delicados** (correo, usuario, rol, permisos, estado, módulos y todo lo de tu propia cuenta): NEBULA muestra la lista de cambios y pide tu contraseña.
- **Tu cuenta** no se puede desactivar, mover ni degradar. Antes de cambiar tu correo, genera tu código de recuperación.
- **Nombre del bar:** al cambiarlo se actualiza en recibos, clientes, TV y paneles. Las ventas ya hechas no se modifican. El enlace /bar/… no cambia, para no dañar los códigos QR.
- **Registro de modificaciones:** quién, qué cuenta, qué dato, valor anterior y nuevo, fecha y hora. No guarda contraseñas ni imágenes.
