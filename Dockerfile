FROM python:3.12-slim
WORKDIR /app
COPY opendiscovery ./opendiscovery
RUN useradd --system --uid 10001 discovery && mkdir -p /data && chown discovery /data
USER discovery
ENV OPENDISCOVERY_DB=/data/opendiscovery.sqlite3 PYTHONDONTWRITEBYTECODE=1
VOLUME ["/data"]
EXPOSE 8080
CMD ["python","-m","opendiscovery","serve","--host","0.0.0.0"]
