FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1

RUN useradd -m -u 1000 appuser
WORKDIR /app

COPY requirements.txt .
RUN pip install --require-hashes -r requirements.txt

COPY manage.py ./
COPY osce_fup_portal ./osce_fup_portal
COPY fup_consult ./fup_consult
RUN mkdir -p /app/data/media && chown -R appuser:appuser /app/data
# A throwaway key, only so that collectstatic can load the settings during the build.
RUN DJANGO_SECRET_KEY=build-only-key-never-used-at-runtime-0000 python manage.py collectstatic --noinput

USER appuser
EXPOSE 8000
# --dirty-workers 0 keeps the code named in CVE-2026-157163 unused (see SECURITY.md).
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "2", "--threads", "4", \
     "--timeout", "300", "--dirty-workers", "0", "--no-control-socket", \
     "osce_fup_portal.wsgi:application"]
