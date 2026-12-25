# TuRockola: publicación en Railway

Esta es una preparación para desplegar un prototipo, no una publicación realizada.

1. Sube estos archivos a la raíz de un repositorio privado de GitHub (sin claves ni bases de datos).
2. En https://railway.com/ crea un proyecto y agrega un servicio desde ese repositorio.
3. Añade un volumen al servicio con ruta /data (para conservar SQLite).
4. En Variables configura ADMIN_PASSWORD (contraseña única de 8 caracteres o más), YOUTUBE_API_KEY (clave de YouTube Data API v3 restringida a esa API), DB_PATH=/data/rockola.db y COOKIE_SECURE=1. No publiques las claves ni las pegues en chats. Railway proporciona PORT.
5. Despliega y en Settings > Networking genera un dominio público HTTPS. Revisa los logs si falla. El volumen y las cuotas pueden tener costos.
6. Abre el dominio en el celular o PC. Inicia sesión en administrador con tu contraseña. Abre el reproductor en el equipo conectado al sonido; activa la reproducción manualmente si el navegador lo exige.

Antes de uso público: revisar seguridad, límites de tráfico y respaldos; el servidor HTTP incluido es un prototipo. Verificar condiciones de YouTube y derechos de reproducción pública en Colombia. La API no concede autorización comercial ni garantiza que todos los videos sean reproducibles. Ver README.md.

## Superadministrador (multibar)

En Variables agrega `SUPERADMIN_PASSWORD` (mínimo 10 caracteres, distinta de `ADMIN_PASSWORD`) y entra en `/super` con el usuario `superadmin`.
