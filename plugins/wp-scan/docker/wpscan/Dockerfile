FROM ruby:3.3-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libcurl4-openssl-dev \
    python3 \
    python3-venv \
    git \
    curl \
    && gem install wpscan --no-document \
    && apt-get purge -y build-essential \
    && apt-get autoremove -y \
    && rm -rf /var/lib/apt/lists/*

ENV VIRTUAL_ENV=/opt/venv
ENV PATH="$VIRTUAL_ENV/bin:${PATH}"

COPY docker/wpscan/requirements.txt /tmp/requirements.txt
RUN python3 -m venv "$VIRTUAL_ENV" && \
    pip install --no-cache-dir -r /tmp/requirements.txt

WORKDIR /service

COPY docker/wpscan/main.py .

EXPOSE 8200

CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8200"]
