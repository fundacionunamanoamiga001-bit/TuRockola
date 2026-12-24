FROM python:3.12-slim
WORKDIR /app
COPY app.py party.py music.py catalog.py chat.py index.html tv.html logo.jpg ./
ENV DB_PATH=/data/rockola.db COOKIE_SECURE=1
EXPOSE 8000
CMD ["python", "app.py"]
