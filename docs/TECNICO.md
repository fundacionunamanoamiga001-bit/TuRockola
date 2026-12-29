# Documentación técnica

Python 3.10+ sin dependencias externas, SQLite y HTML/JS sin compilación. Un solo proceso y una sola réplica en Railway, con volumen en `/data`.

## Aislamiento entre bares
Se usa **una base de datos por establecimiento**, no una base compartida con columna `bar_id`. Una consulta sin filtro no puede mezclar bares porque los datos ajenos no están en ese archivo.

- `plataforma.db`: bares, administradores, propietarios, planes, suscripciones, pagos, solicitudes, auditoría y seguridad. Aquí todo lleva `bar_id`.
- `rockola.db`: primer bar (id 1). `bares/<bar_id>/rockola.db`: los demás.
- `multibar.enter(bar_id)` fija el bar en el hilo de cada solicitud; `db()` solo abre la base de ese bar. La televisión (SSE) corre en ese mismo hilo.
- La sesión decide: las cookies son por bar y la del propietario se compara con el bar de su cuenta en cada solicitud (`owners.find`, `Handler.owner`). Un `bar_id` enviado por el navegador se ignora.
- `owners.RULES` abre cada dirección administrativa a un permiso. Una dirección nueva queda cerrada hasta agregarla.

## Archivos
| Archivo | Función |
|---|---|
| `app.py` | Servidor, rutas, música, clientes y panel del bar |
| `multibar.py` | Bares, contexto por solicitud, módulos, marca, auditoría y seguridad |
| `owners.py` | Propietarios: sesión, permisos, invitación, recuperación y alta completa (`onboard`) |
| `billing.py` | Planes, suscripciones, cobros (Nequi y Wompi), comprobantes, vencimientos y ajustes |
| `nequi.py` | Conector con la API oficial de Nequi. Solo habla con Nequi; no decide renovaciones |
| `sitio.py`, `comercial.html`, `nebula/` | Página comercial, política de datos, manuales y solicitudes |
| `qr.py` | Código QR en SVG |
| `perfiles.py` | Perfiles de todas las cuentas y datos del bar. La cuenta sale de la sesión (`profile_of` en `app.py`) y solo se leen los campos de `FIELDS`. Fotos en `profile_photos`; cuentas principales en `main_accounts` (la variable de Railway manda si cambia); `session_who` dice de quién es cada sesión de administrador. La ventana es `nebula/perfil.js` |
| `cuentas.py`, `entrar.html`, `nebula/entrar.js` | Entrada única y gestión de usuarios. La tabla `usuarios` de `plataforma.db` dice de quién es cada correo; las cuentas siguen en sus tablas. Al crearla se copia todo en `backups/usuarios-FECHA`. `registros` guarda las cuentas pedidas en `/api/entrar/crear` hasta que `approve` las crea; `renew` (`/api/entrar/credenciales`) cambia correo o contraseña sobre la misma cuenta. |
| `servicio.py` | Fiados (cuentas abiertas de `pos_sales` con `fiado`), domicilios (`orders.delivery`), alertas (`orders.seen`), agotados (`pos_products.soldout`) y más vendidos. |
| `nebula/alertas.js` | Barra de pedidos nuevos del POS y del panel; consulta cada 4 segundos. |
| `productos.py` | Catálogo central de productos (`catalog_products` y `catalog_checks` en `plataforma.db`). La carga inicial es repetible: `INSERT OR IGNORE`, no pisa cambios. Agregar un código pendiente a un bar exige `validated: true`. Aprende en segundo plano: `catalog_sources` (qué bar escaneó o registró cada código) y `catalog_prices` (precios por bar, con fecha). Referencias: 90 días de vigencia, promedio desde 3 bares y con preferencia por los últimos 30 días |
| `pos.py`, `party.py`, `ruleta.py`, `parques.py`, `chat.py`, `radio.py`, `music.py`, `catalog.py`, `clientes.py` | Módulos del bar |
| `tests/` | Pruebas automáticas |

## Rutas públicas
`/` y `/entrar` (pantalla de ingreso; `/` lleva directo al menú a un cliente del primer bar que ya entró), `/cuenta` (crear, cambiar o recuperar una cuenta), `/cliente` (clientes del primer bar), `/bar/<enlace>/…`, `/admin`, `/tv`, `/pos`, `/propietarios`, `/super`, `/nebula-club`, `/privacidad`, `/manual`, `/salud`, `/api/pagos/wompi`, `/api/pagos/nequi/<clave>`. Ninguna ruta anterior cambió. Con `COMMERCIAL_HOST`, solo en esos dominios `/` es la página comercial.

## Pagos con Nequi
Usa pagos con notificación push, API versión 2. Configuración y certificación: `docs/NEQUI.md`.

1. El propietario escribe su celular Nequi. El bar sale de su sesión, y el plan y el valor de la base.
2. Se guardan el pago (`payments`) y su envío (`nequi_requests`) **antes** de llamar a Nequi. Un índice único impide dos cobros de Nequi abiertos en un bar.
3. Nequi devuelve el identificador de la transacción y el propietario aprueba en su app. Vence a los 45 minutos.
4. El estado se confirma con `getstatuspayment`: lo consulta el servidor cada 15 segundos, la pantalla cada 5 y también al llegar un aviso. Solo `35` con el valor exacto aprueba.
5. `settle`, el mismo de Wompi, renueva una sola vez, reactiva, audita y avisa.

| Respuesta de Nequi | Estado aquí | Renueva |
|---|---|---|
| 35 y valor exacto | Aprobado | Sí |
| 35 y otro valor | Por revisar | No |
| 33 | En proceso | No |
| 10-455, 71 | Rechazado o cancelado | No |
| 10-454 | Vencido | No |
| Otra, error o sin respuesta | Sigue en proceso | No |

**Envío sin respuesta.** Si Nequi no contesta al enviar, no se sabe si el cobro llegó. Se bloquea otro envío y, al vencer los 45 minutos, se pide el reverso, como indica Nequi. Si no lo acepta, queda **Por revisar**.

**Avisos.** Exigen `NEQUI_WEBHOOK_SECRET` en la dirección o en `x-api-key`. El contenido solo indica qué cobro consultar; nunca aprueba nada.

**Pruebas.** Con `NEQUI_ENV=pruebas` solo pueden pagar los bares de `NEQUI_TEST_BARS`, y esos pagos quedan como «Nequi pruebas»: no suman en Recaudos ni en comisiones.

## Pagos con Wompi
1. El servidor calcula el valor, crea la referencia y firma con SHA-256: referencia + centavos + COP + vencimiento + secreto de integridad.
2. El propietario paga en `checkout.wompi.co`.
3. Wompi notifica a `/api/pagos/wompi`. Se valida la firma y el ambiente, y **además** se consulta la transacción en la API de Wompi, porque la firma puede no cubrir la referencia.
4. `settle` compara referencia, moneda y valor, y aplica una sola vez (`BEGIN IMMEDIATE`).
5. Respaldo: cada 30 minutos `tick` vuelve a preguntar por los pagos abiertos.

Si Wompi no responde se contesta 503 para que repita el aviso. La base impide borrar pagos, cambiar su valor o su bar, y pasar un aprobado a otro estado que no sea anulado.

Se eligió Wompi por tener la comisión publicada más baja de las tres evaluadas y una sola tarifa para tarjetas, PSE y Nequi. Referencias de diciembre de 2026, antes de IVA: Wompi 2,65 % + $700; Mercado Pago 2,79 % a 3,29 % + $800 según el plazo; PayU (en transición a Rapyd) 3,29 % + $300. Confirma la tarifa al contratar. Para cambiar de proveedor se reemplazan `checkout`, `confirm` y `valid_event`.

## Seguridad
- Contraseñas con PBKDF2-SHA256, 200.000 iteraciones y sal propia. Sesiones e invitaciones: solo se guarda su huella SHA-256.
- Cambiar credenciales ajenas (`owner_password`, `owner_temp`, `owner_invite`, `admin_reset`) exige además la clave del superadministrador en `auth`. La temporal generada viaja una vez en la respuesta; solo se guarda su huella.
- Cookies `HttpOnly`, `SameSite=Strict` y `Secure`; HSTS, `nosniff`, `X-Frame-Options` y `frame-ancestors`.
- Solo se aceptan cuerpos JSON con tope de tamaño. Hay límites de intentos en todos los ingresos, pagos y formularios.
- El `Host` solo elige la portada; nunca se usa para armar enlaces.

## Calculadora y cuentas del POS
- `ventas()` en `pos.html` es la única pantalla de venta. `target` dice a qué cuenta se agrega: venta directa, mesa o barra, cuenta pendiente o pedido.
- `cart` es lo que falta por guardar. Se copia en `localStorage` por bar y usuario, con su clave de operación, para que recargar no lo pierda ni lo registre dos veces.
- Una cuenta pendiente es una fila abierta de `pos_sales` sin mesa y con `title`. Usa las mismas funciones que una mesa. `hold` la crea; `void` la cancela con motivo y autorización.
- `checkout` agrega lo nuevo y cobra en una sola transacción. `expected` debe ser el saldo exacto: si otra persona cambió la cuenta, responde 409.
- Lo que está en cuentas abiertas ya se restó de `stock` y se informa aparte como `held`.
- Cambiar el precio de una línea exige el permiso `productos` y queda en el registro.

## Escáner y cantidades del POS
- `setQty` en `pos.html` es el único lugar que cambia una cantidad. `addProduct` suma lo escrito en CANTIDAD A INGRESAR.
- Los lectores físicos se reconocen por la velocidad de las teclas (promedio menor de 50 ms) y no dependen del campo activo.
- `over` da una autorización de 15 minutos para vender sin existencias, atada al bar, al empleado y a los productos. Vive en memoria: un reinicio la borra.
- `order_edit` solo cambia pedidos pendientes, compara la versión que se abrió y no toca el inventario.
- `add_items` suma en el mismo renglón si coinciden producto, precio, costo y empleado.

## Migración y reversa
Al arrancar por primera vez se copian `plataforma.db` y la base de cada bar a archivos `.antes-saas.bak` y se **agregan** tablas; no se borra ni cambia ninguna. Los bares existentes quedan de cortesía, con todo habilitado. Para volver atrás basta desplegar el commit anterior: la versión previa abre la misma base y omite las tablas nuevas. Probado en ambos sentidos.

## Copias
Diarias, 7 por base, en `backups/` de cada bar y `backups-plataforma/`. Están en el mismo volumen: conviene activar además las copias del volumen en Railway.

## Pruebas
`python3 -m unittest -v tests.test_plataforma` levanta el servidor con datos temporales y un Wompi y un Nequi simulados. Cubre alta de bares, aislamiento de clientes, créditos, ventas, productos, música y mensajes, accesos cruzados, módulos por plan, pagos falsos, repetidos, anulados y perdidos, vencimiento, suspensión, reactivación, página comercial y reinicio.

## Límites conocidos
- SQLite y una sola réplica: suficiente para empezar, pero no se puede escalar a varias instancias. Antes de acercarse a cientos de bares hay que medir y planear PostgreSQL y un servidor de aplicación.
- El volumen actual es de 500 MB y cada bar guarda 7 copias: vigila el espacio.
- YouTube permite 100 búsquedas al día para todos los bares juntos (`search.list`, cuota propia; se reinicia a las 3:00 a. m. de Colombia, 2:00 en el horario de verano de California). Las consultas de videos usan otra cuota, de 10.000. `catalog.api` reintenta las fallas pasajeras, guarda las búsquedas en `busquedas.db` (7 días las de personas, 20 horas las automáticas, compartidas entre bares) y, agotada la cuota, solo vuelve a probar cada 15 minutos. Mientras tanto se ofrecen canciones ya conocidas. Para crecer hay que pedirle a Google una ampliación de «Search Queries per day».
- Hay un solo usuario superadministrador y no tiene segundo factor.

## Fila musical
- El orden está en un solo lugar: `music.ORDER`. Sale de `requests.mesa`: cualquier mesa es CLIENTE, `Barra` es ADMINISTRADOR y `DJ` es AUTOMÁTICA. Dentro de cada grupo manda `pos` y, si no hay, el orden de llegada.
- La automática no se encola: `music.pick` elige una solo cuando `nextsong` no encuentra solicitudes.
- `admin_song` y `/api/control` `play` nunca cambian la canción actual. Solo la cambian el final del video, `next`, eliminar o bloquear la que suena.
- `requests.asked_by` guarda qué administrador la pidió. Ese nombre y el del cliente solo salen en `music.fila` (panel y POS), nunca en `/api/state` ni en la TV.
- `YOUTUBE_API_URL` existe para simular YouTube en las pruebas; en producción no se configura.

`categorias.py` guarda las categorías del POS (`pos_categories`); los productos conservan el nombre de su categoría y al renombrarla se actualizan juntos. La paleta común está en `nebula/imagen.css`.

`bajas.py` archiva, reactiva y elimina bares. Estados en `bars.status`: `active`, `suspended`, `archived` y `deleted` (solo queda el nombre). `bar_bajas` es de solo agregar.

`nebula/logos.js` abre en grande el logo del bar al tocarlo y prepara los logos nuevos sin perder calidad. `/api/logo` dice de qué bar es y si ya cargó uno.

## Pantalla de TV
`/api/tv/state` y `/api/tv/events` llevan `bar` (nombre, contacto y huella `logo` del archivo, siempre del bar de la dirección) y `screen` (`tv_mode`: `logo`, `limpia` o `franja`; `tv_info`). La página guarda el id del bar y se recarga si llegara otro. La cola no se dibuja, pero sigue igual en el servidor. Las letras son los subtítulos del reproductor de YouTube: su tamaño se pide con `setOption('captions',…)`; el color y la sombra dependen de YouTube. Las normas de YouTube (*Required Minimum Functionality*) no admiten elementos encima del reproductor incrustado: el modo `franja` es el que los deja fuera. Si se corta la conexión, la página no se recarga: consulta cada 3 segundos y rehace la conexión en vivo. Una TV abierta conserva la versión con la que se abrió hasta que alguien la recargue.

## Canciones no disponibles (`rescate.py`)
La pantalla avisa con `POST /api/tv/ended {id,error:true,code}`. Es pública, así que el servidor consulta primero a YouTube (`videos.list`, 1 de cuota); si no lo confirma, actúa solo en los primeros 90 segundos y máximo 5 veces cada 10 minutos por bar. Un aviso por video: no hay ciclos. El reemplazo cambia el video de la misma solicitud (conserva id, puesto, dedicatoria y crédito) y admite 2 versiones por solicitud. Las candidatas deben ser la misma canción y artista, insertables, visibles en Colombia y de fuente autorizada (`licensedContent`, VEVO, Topic o canal del artista). Buscar gasta 100 de cuota: máximo `RESCUE_SEARCHES` (10) al día en toda la plataforma, con resultados guardados 7 días en `versiones`. Las solicitudes con más de una hora en fila se comprueban antes de sonar y la música automática se repasa una vez al día (`no_disponible`). Todo queda en `music_fallas`.

## Edición total (`edicion.py`, `nebula/edicion.js`)
`GET /api/super/ficha?kind&bar&ref` (`kind=bar` para solo el establecimiento) y `POST /api/super/ficha_guardar` con `person`, `access`, `role`, `establishment`, `config` y `demo`: solo los campos cambiados. Se valida todo antes de escribir, en una transacción de `plataforma.db` y otra del bar. `access`, `role`, `config.off` y toda la cuenta súper exigen `auth`. El acceso es propio de NEBULA: el correo vive en la tabla de cada cuenta y `usuarios` es el directorio; su `id` se conserva al cambiar de tipo o bar. Un empleado que cambia de bar sí estrena fila en `pos_users`, porque cada bar tiene su base. `cambios` es el registro con valor anterior y nuevo. `multibar.renamed` lleva el nombre nuevo a `room` y `pos_name`.

## Autorregistro y prueba de 24 horas (`autorregistro.py`)

`POST /api/sitio/registro` crea propietario, bar (`multibar.create_bar`) y suscripción de prueba con el plan Premium, y abre la sesión del portal. La tabla `autorregistro` de `plataforma.db` guarda registro, inicio, vencimiento, estado y avisos; los datos personales siguen en `owners` y `bars`. Manda `subscriptions.expires`: al cumplirse, `expire()` suspende el bar como una suspensión por pago (`suspended=1`), así un pago o una ampliación lo reactiva solo. Se revisa en cada solicitud del bar y cada 20 s. Activarlo a mano da 7 días. Solo afecta a los bares de esa tabla. Pantallas: `nebula/registro.js`, `nebula/prueba.js` (se agrega a la página solo durante la prueba) y `nebula/autorregistro.js` (Control Central). Límites: 5 registros por conexión y 100 en total al día. Un bar en prueba no sale en la lista pública de la entrada.

## Orden de los botones del panel (`botones.py`, `nebula/ordenar.js`)

`GET/POST /api/panel/botones {orden:[nombres]}`. Se guarda por cuenta en `settings` de la base del bar (`botones:admin` o `botones:propietario:ID`; el portal del propietario, con `panel=portal`, en `botones:portal:ID`); lista vacía = orden original. En la página solo se cambia la propiedad CSS `order`: los botones, sus permisos y sus funciones no se tocan.

## Hora de los pedidos por mesa (`rondas.py`)

Cada envío a una cuenta (`pos.add_items`) agrega una fila en `pos_rounds` de la base del bar, dentro de la misma transacción: bar, mesa, cuenta, quién, productos, cantidades y hora (segundos UTC; se muestra en America/Bogota). La venta directa de mostrador no se registra. Unos disparadores de la base impiden cambiar o borrar filas; solo `account` cambia al unir cuentas. `accounts` devuelve `last` y `clock`; el contador usa el reloj del servidor. Historial: `GET rounds?place=MESA&before=ID`, de 40 en 40. Las cuentas anteriores a esta función muestran la hora de su último producto.

## Traslado de productos (`traslados.py`)
`POST transfer {sale,from,to,items:[{item,qty}]}` cambia `pos_items.sale` del renglón; si pasa solo una parte, lo divide copiando todas sus columnas. No llama a `stock` ni a `add_items`. Descuento y abonos son de la cuenta: solo viajan si no queda ningún producto. Antes de terminar compara lo que suman las dos cuentas; si no es idéntico, deshace todo. Cada traslado queda en `pos_transfers`, que no se puede cambiar ni borrar. Historial: `GET transfers?place=MESA&before=ID`.

## Vigencia de los datos de YouTube (`vigencia.py`)
Las políticas de YouTube no permiten guardar sus datos más de 30 días sin volver a consultarlos. Una vez al día por bar se renuevan los de más de 20 días con `videos.list` (1 de cuota por cada 50); si YouTube ya no entrega el video, se borran título, canal y miniatura, y sale de listas y biblioteca. `datos_youtube` guarda la última comprobación. Créditos, solicitudes y estadísticas no cambian. En la TV nada va sobre el reproductor: la clase `franja` es fija y `tv_mode` solo decide si lleva logo.

## Categorías de productos (`categorias.py`)
`POST /api/pos/product` exige `category` al crear; al editar sin ella conserva la actual. `category_assign {items:[{product,to}]}` cambia solo la categoría, todo o nada. `category_toggle` activa o desactiva. `offer()` agrega una única vez a cada bar las categorías que le falten (`pos_categories_offer`), sin tocar productos ni reponer las eliminadas. `HINTS` propone la categoría según el nombre; nunca se aplica sin que alguien confirme.
