# Activar el cobro con Nequi

La integración está lista. Falta lo que solo Nequi puede entregar a tu empresa. Tener la app Nequi o Nequi Negocios **no** basta: se necesita la API de pagos con notificación push para empresas.

## 1. Vincular la empresa
1. Regístrate en https://portal-b2b.nequi.com.co y pide **API de pagos con push**. Se necesita NIT.
2. Pregunta la tarifa y a qué cuenta te consignan. Nequi informa que envía el dinero al día siguiente a una cuenta Bancolombia.
3. Pide las claves de pruebas (QA).
4. Pide también habilitar los avisos (webhook) y pregunta cómo se autentican. Son opcionales.

## 2. Probar
En Railway → servicio → **Variables**. No pegues las claves en chats.

| Variable | Valor |
|---|---|
| `NEQUI_CLIENT_ID` | Client ID de pruebas |
| `NEQUI_CLIENT_SECRET` | Client Secret de pruebas |
| `NEQUI_API_KEY` | API Key de pruebas |
| `NEQUI_COMMERCE_CODE` | Código de comercio que asigna Nequi |
| `NEQUI_ENV` | `pruebas` |
| `NEQUI_TEST_BARS` | Número del bar de prueba (varios, separados por coma) |
| `NEQUI_WEBHOOK_SECRET` | Clave inventada por ti, de 24 letras y números o más |

Crea un bar de prueba con plan y precio, entra a su portal y toca **PAGAR MI MENSUALIDAD**. En pruebas, los demás bares no pueden pagar con Nequi.

Dirección para los avisos: `https://TU-DOMINIO/api/pagos/nequi/TU_NEQUI_WEBHOOK_SECRET`

## 3. Certificar
Nequi pide evidencias en un solo correo a soportenegocios@nequi.com.co, con asunto «Certificación API de pagos con push- (NIT DE LA EMPRESA)»: un documento con petición y respuesta de cada caso, y video o imágenes de la experiencia. Responden en máximo 4 días hábiles.

`nequi.py` imprime petición y respuesta sin mostrar claves. Solo funciona en pruebas:

| Caso | Comando |
|---|---|
| Envío y pago exitoso | `python3 nequi.py enviar CELULAR 1000`, aprobar en la app y `python3 nequi.py estado ID` |
| Pago rechazado | Enviar, rechazar en la app y consultar el estado |
| Pago vencido | Enviar, esperar 45 minutos y consultar el estado |
| Celular sin Nequi | Enviar a un número sin cuenta |
| Reverso exitoso | Enviar, aprobar y `python3 nequi.py revertir CELULAR 1000 MENSAJE` |

## 4. Producción
1. Cambia las cuatro claves por las de producción. Las de pruebas no sirven.
2. Pon `NEQUI_ENV` en `produccion`.
3. Haz un pago real de tu propio bar de prueba y revisa **Recaudos**.
4. Si quieres que el bar se suspenda solo al vencer el plazo, actívalo en **Ajustes**. Viene apagado.

## Si Nequi cambia una dirección
`NEQUI_AUTH_URL` y `NEQUI_API_URL` reemplazan las direcciones publicadas. Confirma con Nequi la del token de pruebas: aquí se usa `https://oauth.sandbox.nequi.com/oauth2/token`, igual a la de producción.

Fuentes: https://developer.nequi.com.co/documentacion/pagos-notificaciones-push · https://developer.nequi.com.co/documentacion/token-seguridad · https://www.nequi.com.co/negocios/como-te-integras
