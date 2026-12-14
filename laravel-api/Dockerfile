# syntax=docker/dockerfile:1
# Image de l'API Laravel pour le lab 14 : PHP-FPM + nginx dans UN conteneur (laravel-backend),
# nginx ecoute sur 8000 dans le reseau Docker (cible Prometheus laravel-backend:8000).
# PHP 8.3 car le composer.lock est resolu pour 8.3 (voir README du lab 11).

# ---- Base : PHP-FPM alpine + extensions (pdo_mysql, opcache, apcu) + nginx ----
FROM php:8.3-fpm-alpine AS base
# APCu : stockage partage entre les workers FPM pour les compteurs Prometheus
RUN apk add --no-cache nginx \
 && apk add --no-cache --virtual .build-deps $PHPIZE_DEPS \
 && docker-php-ext-install pdo_mysql opcache \
 && pecl install apcu \
 && docker-php-ext-enable apcu \
 && apk del .build-deps \
 && rm -rf /tmp/* /usr/src/php* /var/cache/apk/*
RUN { \
      echo 'opcache.enable=1'; \
      echo 'opcache.validate_timestamps=0'; \
      echo 'opcache.memory_consumption=64'; \
      echo 'opcache.max_accelerated_files=10000'; \
    } > /usr/local/etc/php/conf.d/opcache-prod.ini
COPY docker/php/apcu.ini /usr/local/etc/php/conf.d/zz-apcu.ini
COPY docker/php/zz-lab14.conf /usr/local/etc/php-fpm.d/zz-lab14.conf
COPY docker/nginx/nginx.conf /etc/nginx/nginx.conf
WORKDIR /var/www

# ---- Etape de build : dependances Composer ----
FROM base AS vendor
COPY --from=composer:2 /usr/bin/composer /usr/bin/composer
COPY composer.json composer.lock ./
RUN composer install --no-dev --no-scripts --no-autoloader --no-interaction --prefer-dist \
 && composer clear-cache
COPY . .
RUN composer dump-autoload --optimize --classmap-authoritative --no-dev \
 && php artisan package:discover --ansi \
 && php artisan l5-swagger:generate \
 && rm -rf tests docker storage/logs/*.log \
 && find vendor/swagger-api/swagger-ui -mindepth 1 -maxdepth 1 ! -name dist -exec rm -rf {} + \
 && find vendor -type f \( -name '*.map' -o -name '*.md' \) -delete

# ---- Image finale ----
FROM base AS app
COPY --from=vendor --chown=www-data:www-data /var/www /var/www
COPY --chmod=755 docker/entrypoint.sh /usr/local/bin/entrypoint
RUN chmod -R ug+rwX storage bootstrap/cache
# nginx et PHP-FPM tournent tous les deux en www-data (non root)
USER www-data
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=40s --retries=5 \
  CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8000/health"]
ENTRYPOINT ["entrypoint"]
