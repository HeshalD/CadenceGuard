# DEVELOPMENT ONLY. Production does not use Docker: the API runs under systemd on the EC2 box
# (see docs/deployment.md). Note this CMD binds 0.0.0.0 without the Basic Auth guard in app.serve.
FROM python:3.11-slim
WORKDIR /srv
COPY pyproject.toml ./
COPY app ./app
RUN pip install --no-cache-dir .
COPY . .
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
