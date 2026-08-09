FROM python:3.12-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    curl \
    && rm -rf /var/lib/apt/lists/*

RUN git clone https://github.com/Tuhinshubhra/CMSeeK.git /opt/cmseek

ENV VIRTUAL_ENV=/opt/venv
ENV PATH="$VIRTUAL_ENV/bin:${PATH}"

COPY docker/cmseek/requirements.txt /tmp/requirements.txt
RUN python3 -m venv "$VIRTUAL_ENV" && \
    pip install --no-cache-dir -r /tmp/requirements.txt && \
    pip install --no-cache-dir -r /opt/cmseek/requirements.txt

WORKDIR /service

COPY docker/cmseek/main.py .

EXPOSE 8202

CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8202"]
