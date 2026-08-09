FROM php:8.3-cli-bookworm

ADD https://github.com/mlocati/docker-php-extension-installer/releases/latest/download/install-php-extensions /usr/local/bin/
RUN chmod +x /usr/local/bin/install-php-extensions && \
    install-php-extensions zip

COPY --from=composer:latest /usr/bin/composer /usr/bin/composer

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-venv \
    git \
    unzip \
    && rm -rf /var/lib/apt/lists/*

RUN composer global config --no-plugins allow-plugins.phpstan/extension-installer true && \
    composer global require --no-interaction --no-progress \
    phpstan/phpstan:^2 \
    phpstan/extension-installer:^1 \
    szepeviktor/phpstan-wordpress:^2 \
    php-stubs/wordpress-stubs:^6 && \
    ln -s /root/.composer/vendor/bin/phpstan /usr/local/bin/phpstan

ENV VIRTUAL_ENV=/opt/venv
ENV PATH="$VIRTUAL_ENV/bin:${PATH}"
COPY docker/sast/phpstan/requirements.txt .
RUN python3 -m venv "$VIRTUAL_ENV" && \
    pip install --no-cache-dir -r requirements.txt

WORKDIR /service

COPY docker/common /service/common
COPY docker/sast/phpstan/main.py .
COPY docker/sast/phpstan/phpstan.neon /service/phpstan.neon

EXPOSE 8097

ENTRYPOINT []
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8097"]
