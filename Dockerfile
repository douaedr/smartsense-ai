FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONTZPATH=""
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --retries 10 --timeout 60 -r requirements.txt

COPY . .
RUN DJANGO_SECRET_KEY=build python manage.py collectstatic --noinput \
    && useradd --uid 1000 --create-home app \
    && mkdir -p /data && chown app:app /data

USER app
EXPOSE 8000

# Premier démarrage : base de données, comptes et clé des notifications, puis le site.
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py init_comptes && exec gunicorn projet.wsgi --bind 0.0.0.0:8000 --workers 2 --threads 4 --timeout 120"]
