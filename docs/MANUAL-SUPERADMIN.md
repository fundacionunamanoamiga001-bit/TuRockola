# Manual de administración

Guía del panel **NEBULA CLUB – CONTROL CENTRAL**, en `/super`. Solo lo abre quien tiene la clave de superadministrador.

## Antes de vender
1. Los precios se manejan por interno: la página comercial muestra los planes sin valores y con botón para cotizar. En **Planes** revisa los módulos y escribe tus precios; solo los ves tú y el propietario que tenga ese plan. Si quieres mostrarlos a todos, enciéndelo en **Ajustes** y marca cada plan como **Publicado**.
2. En **Ajustes** completa WhatsApp, correo, nombre legal y NIT. Sin nombre legal y correo, el formulario comercial queda cerrado.
3. En Railway agrega las claves de correo y de Wompi (ver "Claves en Railway").

## Incorporar un bar
1. En **Bares** toca **Incorporar nuevo bar**. Si llegó por la página comercial, usa **Convertir en bar** en **Solicitudes** y los datos se llenan solos.
2. Escribe los datos del bar, elige el plan y escribe el nombre del propietario.
3. Al guardar se crean el bar, su plan, sus módulos y la cuenta del propietario.
4. El propietario recibe un enlace por correo. Si el correo no está activo, el panel te muestra el enlace para enviarlo por WhatsApp. **No se vuelve a mostrar.**

Si el enlace venció, abre el propietario y toca **Enviar enlace de acceso**.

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

Si activas la suspensión automática en **Ajustes**, antes de suspender se consulta el estado real en Wompi. Si Wompi no responde o hay un pago en proceso, no se suspende. Al aprobarse el pago, el bar vuelve solo. Un bar que suspendiste a mano no se reactiva con un pago.

## Pagos
En **Pagos** están los últimos 100. **Por revisar** significa que el valor recibido no coincide: compáralo en tu cuenta de Wompi antes de hacer algo. Las devoluciones se hacen en Wompi; si anulas un pago allá, aquí se descuenta el período.

## Seguridad
- **Seguridad** muestra ingresos fallidos, notificaciones de pago rechazadas y todos los cambios.
- Usa una clave de superadministrador larga, que no uses en otro lugar.
- Suspende de inmediato la cuenta de un propietario que ya no trabaje con el bar.

## Claves en Railway
Se agregan en el servicio, sección **Variables**. Nunca las pegues en chats.

- `BREVO_API_KEY` y `MAIL_FROM`: correos automáticos.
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
