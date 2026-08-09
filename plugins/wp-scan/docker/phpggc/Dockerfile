FROM php:8.3-cli-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-venv \
    git \
    && rm -rf /var/lib/apt/lists/*

RUN git clone https://github.com/ambionics/phpggc.git /opt/phpggc && \
    chmod +x /opt/phpggc/phpggc && \
    ln -s /opt/phpggc/phpggc /usr/local/bin/phpggc

ENV VIRTUAL_ENV=/opt/venv
ENV PATH="$VIRTUAL_ENV/bin:${PATH}"

COPY docker/phpggc/requirements.txt /tmp/requirements.txt
RUN python3 -m venv "$VIRTUAL_ENV" && \
    pip install --no-cache-dir -r /tmp/requirements.txt

WORKDIR /service

COPY docker/phpggc/main.py .

EXPOSE 8201

CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8201"]
