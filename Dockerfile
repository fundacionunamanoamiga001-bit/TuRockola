FROM python:3.12-slim
WORKDIR /app
COPY app.py party.py music.py catalog.py chat.py pos.py ruleta.py radio.py clientes.py parques.py parques.html multibar.py owners.py billing.py nequi.py sitio.py vendedores.py productos.py perfiles.py servicio.py cuentas.py categorias.py rondas.py vigencia.py traslados.py bajas.py rescate.py edicion.py botones.py autorregistro.py mensajeros.py avisos.py geo.py geo.html inscripciones.py colaboradores.py despachos.py vista.py unirse.html entrar.html cuenta.html vendedores.html qr.py comercial.html propietarios.html super.html pos.html index.html tv.html logo.jpg ./
COPY nebula ./nebula
COPY docs ./docs
ENV DB_PATH=/data/rockola.db COOKIE_SECURE=1
EXPOSE 8000
CMD ["python", "app.py"]
