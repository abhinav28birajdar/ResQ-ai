FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 RESQ_DATA=/var/lib/resq RESQ_ENV=development
WORKDIR /opt/resq
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --disable-pip-version-check -r requirements.txt \
    && python -m pip check \
    && useradd --system --uid 10001 --no-create-home resq \
    && install -d -o resq -g resq -m 0700 /var/lib/resq
COPY services/ ./services/
USER resq
EXPOSE 8181
CMD ["python","-m","uvicorn","services.api.main:app","--host","0.0.0.0","--port","8181","--no-access-log","--no-proxy-headers"]
