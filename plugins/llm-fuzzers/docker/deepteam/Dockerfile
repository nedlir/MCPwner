FROM python:3.12-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY docker/deepteam/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

WORKDIR /service

COPY docker/deepteam/main.py .

EXPOSE 8213

CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8213"]
