FROM python:3.12-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Upstream ships as a Poetry project; install straight from source.
RUN git clone --depth 1 https://github.com/cyberark/FuzzyAI.git /opt/fuzzyai && \
    pip install --no-cache-dir /opt/fuzzyai

COPY docker/fuzzyai/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

WORKDIR /service

COPY docker/fuzzyai/main.py .

EXPOSE 8211

CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8211"]
