# NotIA · Imagen de la prueba de carga local (PR 5.3). No se usa en Azure.
#
# Reproduce el paquete que se despliega en App Service: Python 3.12 en Linux,
# las dependencias de requirements/base.txt verificadas por hash (como Oryx),
# arranque.sh y gunicorn.conf.py sin cambios. Se construye desde backend/
# (tests/carga/compose.yml); backend/.dockerignore deja fuera backend/.env.
FROM python:3.12.16-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements/base.txt requirements/base.txt
RUN pip install --no-cache-dir --require-hashes -r requirements/base.txt

COPY manage.py gunicorn.conf.py arranque.sh ./
COPY config config
COPY apps apps
COPY db db
COPY tests/__init__.py tests/__init__.py
COPY tests/carga tests/carga

# Sin root: la aplicación corre con un usuario sin privilegios.
RUN useradd --create-home --uid 10001 notia \
    && mkdir -p /app/privado \
    && chown notia /app/privado
USER notia

EXPOSE 8000
CMD ["bash", "arranque.sh"]
