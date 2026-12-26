FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# The inference server runs separately; the web app does not import llama_cpp.
COPY requirements.txt .
RUN grep -v '^llama_cpp_python==' requirements.txt > /tmp/requirements-web.txt \
    && pip install --no-cache-dir -r /tmp/requirements-web.txt gunicorn==23.0.0 \
    && rm /tmp/requirements-web.txt \
    && useradd --create-home --uid 10001 epms \
    && mkdir -p /app/instance /app/uploads \
    && chown epms:epms /app/instance /app/uploads

COPY --chown=epms:epms epms ./epms

USER epms
EXPOSE 5000

CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "4", "epms:create_app()"]
