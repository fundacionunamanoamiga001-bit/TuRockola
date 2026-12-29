# NEBULA CLUB

Plataforma para bares y discotecas: música, mesas, juegos, punto de venta y suscripciones. Un solo proyecto atiende a todos los establecimientos.

- [Manual de administración](docs/MANUAL-SUPERADMIN.md)
- [Manual para propietarios](docs/MANUAL-PROPIETARIOS.md)
- [Documentación técnica](docs/TECNICO.md)
- [Pendientes y autorizaciones](docs/PENDIENTES.md)

Lo que sigue describe los módulos de cada bar.

Incluye búsqueda por nombre mediante YouTube Data API, solicitudes por mesa, fila compartida, aprobación y bloqueo, acceso administrador, reproductor y base SQLite. Incluye créditos cargados por el administrador. No incluye facturación electrónica. Requiere Python 3.10+ y conexión a internet. No hay contraseña predeterminada.

## Menús
**Clientes** (dirección principal): un solo botón REGISTRO / ENTRAR (número, nombre y mesa; sin contraseña ni aprobación); menú Pedir servicios, Jugar y Pedir canciones. Buscar y solicitar canciones, ver lo que suena, mi lista, populares, créditos, historial de consumo y **Solicitar atención**: Misma tanda, Servicio, Cuenta, Limpieza y Otra.

**Administrador** (botón "Administrador" o `/admin`): solo la contraseña `ADMIN_PASSWORD`. Resumen, clientes, registro, mesas, entregar y retirar créditos, movimientos, solicitudes, pedidos, costo por canción, bloqueo, estadísticas, configuración, fila y reproductor.

- El primer pedido de cada mesa se anota en el panel. Misma tanda repite el último confirmado (máximo 12 horas), no cobra y no se confirma sola.
- Al irse los clientes usa **Liberar mesa**, para que los siguientes no repitan su pedido.
- La sesión se recuerda en el celular. El administrador puede bloquear o desbloquear a un cliente.
- Las notificaciones son contadores en el panel (sin sonido).

## Canciones populares
El cliente entra en **Pedir canciones** y elige **Buscar** o **Canciones populares**. "Las más solicitadas" sale de las solicitudes reales; "Éxitos del momento" de la lista musical popular de YouTube en Colombia; los géneros, de búsquedas en YouTube (se actualizan máximo una vez al día para cuidar la cuota). En el panel, **Canciones populares** permite ver cifras y tendencias, destacar o quitar canciones y organizar categorías.

## Música del administrador
Orden de reproducción: 1) lo que elige el administrador, 2) clientes por llegada, 3) DJ automático. **Reproducir ahora** pone la canción de primera (suena al terminar la actual), **Agregar a prioridad** la suma detrás de las otras del administrador y **Reemplazar** corta la actual; si era de un cliente, vuelve a la cola y suena completa después.

## Tres direcciones
- `/cliente`: celulares. No incluye el panel ni el enlace de administrador.
- `/admin`: panel privado con contraseña.
- `/tv`: pantalla pública (solo reproducción, promociones, concursos y puntos por mesa).

La portada `/` es igual a `/cliente`, con el botón Administrador. Los clientes pueden dedicar canciones (se ve en la TV; el panel puede quitar la dedicatoria) y participar en concursos que el administrador abre y sortea en **Juegos y concursos**.

## Rockola automática
Las canciones de los clientes entran directo a la cola, sin aprobación (siguen costando los créditos configurados). En **Solicitudes musicales en tiempo real** el administrador puede eliminar, saltar, adelantar ("Reproducir ahora" la deja como la siguiente), ver el historial, manejar la lista del DJ automático y las promociones de la TV. Sin solicitudes, el DJ automático usa su lista o repasa lo ya pedido. El cliente ve el estado en **Mis solicitudes** (también en `/cliente`).

## Pantalla TV
Abre `/tv` en el televisor o computador conectado por HDMI y pulsa **Iniciar pantalla** (los navegadores exigen ese toque para permitir sonido y pantalla completa). Es pública y muestra el video, la canción actual y la lista **🎵 PRÓXIMAS CANCIONES** con portada, artista, mesa y puesto (nunca nombres ni celulares). La lista se puede ocultar en Configuración. Pasa sola a la siguiente canción. Desde el panel, en **Fila de canciones**, puedes poner una canción ahora, pausar o saltar. No inicies sesión de administrador en el televisor.

## NEBULA CLUB Party
El botón **🎮 JUEGOS** abre Trivia musical, Verdad o reto, Ruleta y Número secreto. Cada partida queda con la mesa del cliente. Trivia y Número secreto dan puntos (no se convierten en créditos). En el panel, **Juegos Party** permite activar o cerrar juegos, ajustar o reiniciar puntos, administrar actividades y ver partidas. **Liberar mesa** también pone en cero los puntos de esa mesa.

## Probar en un computador
1. Instala Python 3 desde https://www.python.org/downloads/ .
2. En Google Cloud crea un proyecto, habilita YouTube Data API v3 y crea una clave restringida a esa API (https://console.cloud.google.com/apis/library/youtube.googleapis.com). La búsqueda consume cuota; revisa las cuotas en Google Cloud. No compartas la clave.
3. En la carpeta descomprimida ejecuta (Linux/macOS):
```
export ADMIN_PASSWORD='elige-una-clave-larga-y-unica'
export YOUTUBE_API_KEY='tu-clave-api'
python3 app.py
```
En Windows PowerShell:
```
$env:ADMIN_PASSWORD='elige-una-clave-larga-y-unica'
$env:YOUTUBE_API_KEY='tu-clave-api'
py app.py
```
4. Abre http://localhost:8000 . Para una prueba en la misma red Wi-Fi, usa http://IP-LOCAL-DEL-PC:8000 desde los celulares, si el firewall lo permite. No expongas este servidor de prueba directamente a internet.
5. Entra en http://localhost:8000/admin con la contraseña. Abre Reproductor en el equipo conectado al sonido, activa el reproductor e inicia la fila. El navegador puede requerir pulsar reproducir. Los clientes se registran y buscan por nombre.

## Publicación
Para acceso desde internet necesitas un servidor con Python, almacenamiento persistente para DB_PATH, dominio y HTTPS mediante un proxy inverso. Configura ADMIN_PASSWORD, YOUTUBE_API_KEY, COOKIE_SECURE=1 y PORT como variables de entorno. El servidor incluido es una base de prototipo, no un servicio endurecido para producción: antes de comercializar, migrar a un servidor de aplicación de producción, añadir protección antiabuso, gestión de secretos, copias de seguridad, monitorización y controles de acceso por establecimiento. Las sesiones duran 12 horas. La clave se mantiene en el servidor. El acceso por IP detrás de un proxy comparte límites de búsqueda e inicio de sesión; configura correctamente la protección de tráfico en el proxy.

## Derechos y restricciones
La API no concede derechos de ejecución pública ni autorización comercial de YouTube. Verifica las condiciones de YouTube, la disponibilidad de videos insertables y las licencias aplicables en Colombia antes de usarlo en un bar. No todos los videos se pueden reproducir. Si no es posible obtener autorización, utiliza un proveedor de música comercial autorizado. No se garantiza la reproducción automática: depende del navegador y del video.

## Celulares y PC
La interfaz web se adapta a pantallas pequeñas y grandes. No requiere instalar una app en el celular. Para acceder desde otros equipos usa la IP local del PC y el puerto 8000 en la misma red; para acceso desde otras redes se requiere alojamiento HTTPS. El reproductor debe mantenerse abierto en un equipo autorizado.

## Entrada de clientes
Un solo botón **REGISTRO / ENTRAR**: número de celular, nombre y mesa. Sin contraseña, sin correo y sin aprobación.
El número identifica al cliente (no hay cuentas repetidas). El administrador puede bloquear y desbloquear.

## SOLOS Y SOLAS (chat)
Chat privado y voluntario para mayores de 18. Viene **desactivado**: actívalo en /admin → Solos y solas.
Desde ahí se ven participantes y reportes, se bloquea, desbloquea, expulsa por minutos, se eliminan mensajes
y queda el historial de moderación. Los mensajes duran 24 horas y nunca salen en /tv.
El bloqueo va ligado al número y al celular usado; borrando los datos del navegador y usando otro número se podría evadir.

## NEBULA CLUB POS (`/pos`)
Ventas, mesas y cuentas, pedidos, productos, inventario, caja, compras y gastos, reportes y empleados.

1. Entra a `/admin` y toca **POS – PUNTO DE VENTA**.
2. Crea los productos (PRODUCTOS) y abre la caja (CAJA). Sin caja abierta no se puede cobrar.
3. Crea los empleados: cada uno entra en `/pos` con su propia clave.

Dinero en pesos enteros. Los créditos de canciones no mueven la caja. El comprobante es interno: **no es factura
electrónica** (la integración con un proveedor autorizado por la DIAN está pendiente). La base se copia a diario en
`/data/backups` (7 copias, en el mismo volumen: descarga una de vez en cuando desde EMPLEADOS Y PERMISOS).

## Ruleta Loca
JUGAR → Ruleta Loca. El servidor elige el segmento y la pantalla gira hasta él. Se configura en `/admin` →
Juegos y concursos → **Configurar la Ruleta Loca**: retos, categorías, colores, nombre y premios (con tope diario,
máximo uno por mesa al día y código de verificación; márcalos como ENTREGADO al entregarlos).

## Género musical automático
En `/admin` → **Género musical automático** se elige qué suena cuando no hay solicitudes (15 géneros, Crossover y Todos).
El cambio entra en la siguiente canción. Las canciones se buscan en YouTube, solo videos públicos, insertables y disponibles
en Colombia, y quedan guardadas por género: se renuevan cada 3 días, con máximo 20 búsquedas diarias entre todos los bares. Si YouTube falla,
sigue sonando lo guardado y, si no hay nada, la lista del DJ. Un video automático que no se pueda reproducir se salta solo.

## Plataforma multibar

- Panel del propietario: `/super` (variables `SUPERADMIN_PASSWORD`, mínimo 10 caracteres y distinta de `ADMIN_PASSWORD`; `SUPERADMIN_USER` es opcional, por defecto `superadmin`).
- Cada bar: `/bar/<enlace>` (clientes), `/bar/<enlace>/admin`, `/bar/<enlace>/tv`, `/bar/<enlace>/pos`. Los enlaces sin `/bar/` siguen siendo del primer bar (`/bar/nebula`).
- Datos: el primer bar conserva `rockola.db`; cada bar nuevo tiene `bares/<id>/rockola.db`; los bares y sus administradores están en `plataforma.db`. Copias diarias en `backups/` de cada bar y en `backups-plataforma/`. Antes de la conversión se crea `rockola.db.antes-multibar.bak`.
## Portal para propietarios (`/propietarios`)

Botón **SOY PROPIETARIO DE UN BAR** en la pantalla inicial. Las cuentas las crea el superadministrador en `/super` → **Propietarios**: establecimiento, permisos, contraseña temporal, suspender, activar y ver actividad. Al primer ingreso el propietario crea su propia contraseña.

- El bar sale siempre de la cuenta (`owners.bar_id` en `plataforma.db`), nunca del navegador. Cada solicitud valida sesión, bar y permiso (`owners.py`, `RULES`); una dirección administrativa nueva queda cerrada para propietarios hasta agregarla ahí.
- La base impide cuentas sin bar, sesiones de un bar ajeno y roles distintos de `propietario`, y cierra las sesiones al suspender, reasignar o cambiar la contraseña.
- Las sesiones duran 12 horas. Diez intentos fallidos por cuenta en 15 minutos la pausan.
- **Recuperación por correo**: requiere en Railway `BREVO_API_KEY` (clave API de Brevo) y `MAIL_FROM` (remitente verificado en Brevo). Se usa HTTPS porque Railway bloquea SMTP en los planes básicos. Los enlaces usan el dominio de Railway; con dominio propio agrega `PUBLIC_URL=https://tudominio`. Solo se envía a correos que el propietario ya confirmó.

## Notas de la plataforma

- La clave de YouTube y su cuota diaria son compartidas por todos los bares.
