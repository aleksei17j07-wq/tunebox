FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md install.sh run.sh install.bat install.ps1 ./
COPY tunebox ./tunebox
RUN pip install --no-cache-dir -e ".[cloud]"
# один процесс: счётчик попыток входа живёт в памяти
CMD ["sh", "-c", "gunicorn --workers 1 --threads 8 --bind 0.0.0.0:${PORT:-8080} 'tunebox.cloud:wsgi()'"]
