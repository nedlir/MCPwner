FROM python:3.12-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY docker/garak/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

WORKDIR /service

COPY docker/garak/main.py .

EXPOSE 8210

CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8210"]
