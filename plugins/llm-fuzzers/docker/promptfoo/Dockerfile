FROM node:22-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-venv \
    curl \
    && npm install -g promptfoo \
    && rm -rf /var/lib/apt/lists/*

ENV VIRTUAL_ENV=/opt/venv
ENV PATH="$VIRTUAL_ENV/bin:${PATH}"

COPY docker/promptfoo/requirements.txt /tmp/requirements.txt
RUN python3 -m venv "$VIRTUAL_ENV" && \
    pip install --no-cache-dir -r /tmp/requirements.txt

WORKDIR /service

COPY docker/promptfoo/main.py .

EXPOSE 8214

CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8214"]
