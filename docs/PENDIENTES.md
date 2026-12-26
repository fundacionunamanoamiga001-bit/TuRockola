# Pendientes

## Configurar
- [ ] Precios de los tres planes, y publicarlos (`/super` → Planes).
- [ ] WhatsApp, correo, nombre legal, NIT y dirección (`/super` → Ajustes).
- [ ] Brevo: `BREVO_API_KEY` y `MAIL_FROM`.
- [ ] Nequi: seguir `docs/NEQUI.md` (vinculación como comercio, claves de pruebas, certificación y producción).
- [ ] Hacer un cobro real en el ambiente de pruebas de Nequi: hasta ahora se probó con un simulador del contrato publicado.
- [ ] Confirmar con Nequi el formato y la autenticación de sus avisos (webhook): su página de webhooks no carga.
- [ ] Wompi (opcional): cuatro claves, primero de pruebas, y la URL de eventos en su panel.
- [ ] Hacer un pago de prueba real contra Wompi: hasta ahora se probó con un simulador.
- [ ] Dominio: agregarlo en Railway, crear los DNS y definir `PUBLIC_URL` y `COMMERCIAL_HOST`.
- [ ] Ampliar el volumen de Railway y activar sus copias programadas.

## Requieren autorización del propietario de la plataforma
- [ ] Publicar esta versión en producción.
- [ ] Contratar o ampliar servicios: Railway, Brevo, Wompi, dominio.
- [ ] Pasar Nequi y Wompi de pruebas a producción.
- [ ] Activar la suspensión automática.
- [ ] Asignar plan al primer bar (hoy es cortesía).

## Revisar con un profesional
- [ ] Abogado: política de datos, contrato con los bares (incluye el encargo de tratamiento de datos) y términos de servicio, que no están redactados.
- [ ] Registro Nacional de Bases de Datos de la SIC: confirmar si aplica por tamaño.
- [ ] Contador: IVA de la suscripción y facturación electrónica de los cobros.
- [ ] Música: condiciones de YouTube para uso comercial y licencias de ejecución pública (Sayco y Acinpro).
- [ ] Marca: disponibilidad de NEBULA CLUB en la SIC antes de invertir en publicidad.

## Mejoras futuras
- [ ] Contratación automática desde la página, con validación de pago. Hoy la solicitud llega al panel y se aprueba a mano.
- [ ] Segundo factor para el superadministrador.
- [ ] Factura electrónica en el POS.
- [ ] PostgreSQL y varias réplicas cuando crezca el número de bares.
