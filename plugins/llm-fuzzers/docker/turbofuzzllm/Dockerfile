FROM python:3.12-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    curl \
    graphviz \
    && rm -rf /var/lib/apt/lists/*

RUN git clone --depth 1 https://github.com/amazon-science/turbofuzzllm.git /opt/turbofuzzllm && \
    pip install --no-cache-dir /opt/turbofuzzllm

COPY docker/turbofuzzllm/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

WORKDIR /service

COPY docker/turbofuzzllm/main.py .

EXPOSE 8212

CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8212"]
