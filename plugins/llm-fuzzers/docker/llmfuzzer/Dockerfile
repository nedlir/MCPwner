# Pinned to 3.10: upstream pins PyYAML==6.0, whose sdist fails to build under
# Cython 3 (no cp311+ wheel); 3.10 gets a prebuilt wheel so the unmaintained
# requirements install unmodified.
FROM python:3.10-slim-bookworm

ARG LLMFUZZER_REF=main

RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Upstream is unmaintained; clone a fixed ref and install its requirements.
RUN git clone https://github.com/mnns/LLMFuzzer.git /opt/llmfuzzer && \
    cd /opt/llmfuzzer && git checkout "$LLMFUZZER_REF" && \
    pip install --no-cache-dir -r requirements.txt

COPY docker/llmfuzzer/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

WORKDIR /service

COPY docker/llmfuzzer/main.py .

EXPOSE 8215

CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8215"]
