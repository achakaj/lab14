# Lab 14 : monitoring, observabilité et centralisation des logs (Prometheus, Grafana, Loki, Tempo, Docker)

J'ai repris les trois API produits du lab 11 (Spring Boot, Express, Laravel), je les ai instrumentées (métriques, logs JSON, traces) et j'ai monté autour une stack d'observabilité complète avec Docker Compose : Prometheus, Alertmanager, Grafana, Loki, Alloy, Tempo, cAdvisor et un petit récepteur de webhooks pour voir arriver les alertes. Tout a été lancé et vérifié sur ma machine (Windows 11, Docker Desktop 29.2, WSL2) ; les valeurs et les captures d'écran de ce document sont réelles.

## Sommaire

1. [Structure du dépôt](#structure-du-depot)
2. [Concepts et architecture (étapes 2 et 3)](#concepts-et-architecture-etapes-2-et-3)
3. [Prérequis (étape 1)](#prerequis-etape-1)
4. [Installation et lancement](#installation-et-lancement)
5. [Ports](#ports)
6. [Instrumentation des trois API (étapes 4 à 6)](#instrumentation-des-trois-api-etapes-4-a-6)
7. [Prometheus, PromQL et règles (étapes 7 et 8)](#prometheus-promql-et-regles-etapes-7-et-8)
8. [docker-compose.yml (étape 9)](#docker-composeyml-etape-9)
9. [Grafana : datasources et dashboards (étapes 10 à 12)](#grafana-datasources-et-dashboards-etapes-10-a-12)
10. [Logs : Loki, Alloy, logs JSON, LogQL (étapes 13 à 15)](#logs-loki-alloy-logs-json-logql-etapes-13-a-15)
11. [Traces : Tempo et OpenTelemetry (étape 16)](#traces-tempo-et-opentelemetry-etape-16)
12. [Alerting (étape 17)](#alerting-etape-17)
13. [Scénarios de validation (étape 18)](#scenarios-de-validation-etape-18)
14. [Exercices (étape 19)](#exercices-etape-19)
15. [Captures d'écran](#captures-decran)
16. [Livrables et grille de notation (étape 20)](#livrables-et-grille-de-notation-etape-20)
17. [État des 21 étapes](#etat-des-21-etapes)
18. [Problèmes connus du lab et corrections](#problemes-connus-du-lab-et-corrections)
19. [Ce qui n'a pas pu être fait ou mesuré proprement](#ce-qui-na-pas-pu-etre-fait-ou-mesure-proprement)
20. [Suite (étape 21)](#suite-etape-21)

## Structure du dépôt

```
lab14/
  spring-api/        Spring Boot 3.5.16 (copie du lab 11) + actuator, micrometer-registry-prometheus, Micrometer Tracing OTel, logs ECS
  express-api/       Express 5 (copie du lab 11) + prom-client, pino, OpenTelemetry (tracing.js), table sales de l'exercice 1
  laravel-api/       Laravel 12 (copie du lab 11) + promphp/prometheus_client_php (APCu), Monolog JSON, nginx + PHP-FPM sur 8000
  mysql/init/        création des trois bases et des trois utilisateurs MySQL
  observability/
    prometheus/      prometheus.yml, rules/recording.yml, rules/alerts.yml
    alertmanager/    alertmanager.yml
    grafana/         provisioning/ (datasources, dashboards, alerting) et dashboards/*.json
    loki/            loki-config.yaml
    alloy/           config.alloy
    tempo/           tempo.yaml
    webhook/         receiver.py (récepteur des notifications)
  scripts/           00 à 05 (vérification, charge, scénarios, exercice SQL), k6/, capture-screenshots.py,
                     run-queries.sh, log-format-benchmark.py, make-archive.sh, obs.py, lib.sh
  docs/              PROMQL.md, LOGQL.md, REFLEXION.md, evidence/ (sorties réelles), screenshots/
  docker-compose.yml
  .env.example
```

Les dossiers `spring-api`, `express-api` et `laravel-api` sont des copies des sous-projets du lab 11 (le lab 11 n'a pas été modifié). J'ai copié les sources sans `node_modules`, `vendor`, `target` ni `.env`.

## Concepts et architecture (étapes 2 et 3)

Les trois piliers :

- **Métriques** : des nombres agrégés dans le temps (requêtes par seconde, latence p95, mémoire). Peu coûteuses à stocker, parfaites pour les tableaux de bord et les alertes, mais elles disent "quoi" et pas "pourquoi". Ici : Prometheus, qui va chercher (pull) les métriques des applications toutes les 10 s.
- **Logs** : des événements détaillés, un par requête ou par erreur. Ils donnent le contexte (quelle route, quel statut, quelle exception). Ici : les apps écrivent du JSON sur stdout, Alloy lit les logs des conteneurs et les pousse dans Loki.
- **Traces** : le chemin d'une requête à travers les composants (middleware, contrôleur, requête SQL) avec la durée de chaque étape. Ici : OpenTelemetry dans Spring et Node, export OTLP vers Tempo.

**Monitoring** répond à "est-ce que ça marche ?" : des indicateurs connus à l'avance et des seuils (le service répond, moins de 5 % d'erreurs). **Observabilité** répond à "pourquoi ça ne marche pas ?" : pouvoir poser des questions qu'on n'avait pas prévues, en croisant métriques, logs et traces. Dans ce lab, une alerte (monitoring) mène au dashboard, le dashboard mène aux logs de l'erreur (Loki) et le `trace_id` du log mène à la trace (Tempo) : c'est cette navigation qui fait l'observabilité.

```mermaid
flowchart LR
  subgraph apps["API (réseau monitoring-net)"]
    S["spring-backend :8080<br/>/actuator/prometheus"]
    N["nodejs-backend :3000<br/>/metrics"]
    L["laravel-backend :8000<br/>nginx + PHP-FPM, /metrics"]
    DB[(mysql 8.4)]
  end
  S --- DB
  N --- DB
  L --- DB

  P["Prometheus :9090"] -- "pull / scrape toutes les 10 s" --> S
  P -- scrape --> N
  P -- scrape --> L
  P -- scrape --> C["cAdvisor<br/>(mémoire et CPU des conteneurs)"]
  P -- "règles d'alerte" --> AM["Alertmanager :9093"]
  AM -- "webhook" --> W["webhook-receiver :5001"]

  S -- "stdout JSON" --> D[["logs Docker"]]
  N -- "stdout JSON" --> D
  L -- "stderr JSON" --> D
  A["Alloy<br/>(socket Docker en lecture seule)"] -- lit --> D
  A -- push --> LK["Loki :3100"]

  S -- "OTLP HTTP 4318" --> T["Tempo :3200"]
  N -- "OTLP gRPC 4317" --> T

  G["Grafana :3000"] --> P
  G --> LK
  G --> T
  G -- "alerte mémoire 85 %<br/>(Grafana-managed)" --> W
```

## Prérequis (étape 1)

| Outil | Commande | Résultat sur ma machine |
|---|---|---|
| Docker | `docker version` | 29.2.0 (Docker Desktop, WSL2, 8 vCPU, 7,6 Go pour la VM) |
| Compose v2 | `docker compose version` | v2 (plugin). `docker-compose` (v1) n'est pas installé : j'utilise partout `docker compose` |
| Générateur de charge | image `grafana/k6:2.4.0` | lancé dans le réseau Docker du lab, pas d'installation locale |
| Navigateur headless | `pip install playwright` puis `python -m playwright install chromium` | pour les captures d'écran |
| JDK / Node / PHP | 21 / 22.15 / 8.4 (local) | seulement pour lancer les tests unitaires hors Docker |

Avant de démarrer j'ai vérifié que les ports demandés étaient libres (`netstat -ano | findstr LISTENING`) : 3000, 3001, 8080, 8000, 9090, 9093, 3100, 3200, 4317, 4318 et 5001 étaient libres, donc j'ai gardé les valeurs du lab. Ils restent configurables dans `.env` (voir [Ports](#ports)).

## Installation et lancement

```bash
cp .env.example .env
# éditer .env : mots de passe MySQL, API_KEY, LARAVEL_APP_KEY, identifiants Grafana (obligatoire, pas de admin/admin)
#   LARAVEL_APP_KEY : cd laravel-api && php artisan key:generate --show
docker compose up -d --build          # premier build : environ 5 min pour Spring et Node, plus pour Laravel (APCu compilé)
docker compose ps                     # attendre que les services avec healthcheck soient "healthy"
bash scripts/00-check-stack.sh        # cibles, datasources, dashboards, Loki, Tempo (sortie dans docs/evidence/)
```

Puis :

- Grafana : http://127.0.0.1:3000, identifiants = `GF_SECURITY_ADMIN_USER` / `GF_SECURITY_ADMIN_PASSWORD` du `.env` (je ne les écris nulle part ailleurs ; le `.env` n'est pas versionné et `.env.example` ne contient que des valeurs `change-me` à remplacer). L'inscription et l'accès anonyme sont désactivés. Les dashboards sont dans le dossier "Projet Backend - Observabilité".
- Prometheus : http://127.0.0.1:9090 (Status > Targets, Alerts)
- Alertmanager : http://127.0.0.1:9093
- Récepteur d'alertes : http://127.0.0.1:5001 (tableau HTML) ou `/alerts.json`
- API : http://127.0.0.1:8080, http://127.0.0.1:3001, http://127.0.0.1:8000 (en-tête `Authorization: Bearer <API_KEY>` pour `/api/**`, sauf `/api/health`)

Arrêt : `docker compose down` (ajouter `-v` pour supprimer aussi les volumes et repartir de zéro).

Tests unitaires des API (hors Docker) : `cd spring-api && ./mvnw test`, `cd express-api && npm install && npm test`, `cd laravel-api && composer install && php vendor/bin/phpunit`.

## Ports

Tous les ports publiés sont liés à `127.0.0.1` : rien n'est accessible depuis le réseau local, même pas les API.

| Service | Port dans le réseau Docker | Port sur l'hôte | Variable `.env` |
|---|---|---|---|
| Grafana | 3000 | 127.0.0.1:3000 | `GRAFANA_HOST_PORT` |
| nodejs-backend (Express) | **3000** | 127.0.0.1:**3001** | `NODE_HOST_PORT` |
| spring-backend | 8080 | 127.0.0.1:8080 | `SPRING_HOST_PORT` |
| laravel-backend (nginx + PHP-FPM) | 8000 | 127.0.0.1:8000 | `LARAVEL_HOST_PORT` |
| Prometheus | 9090 | 127.0.0.1:9090 | `PROMETHEUS_HOST_PORT` |
| Alertmanager | 9093 | 127.0.0.1:9093 | `ALERTMANAGER_HOST_PORT` |
| Loki | 3100 | 127.0.0.1:3100 | `LOKI_HOST_PORT` |
| Tempo (API) | 3200 | 127.0.0.1:3200 | `TEMPO_HOST_PORT` |
| Tempo OTLP gRPC / HTTP | 4317 / 4318 | 127.0.0.1:4317 / 4318 | `OTLP_GRPC_HOST_PORT`, `OTLP_HTTP_HOST_PORT` |
| webhook-receiver | 5001 | 127.0.0.1:5001 | `WEBHOOK_HOST_PORT` |
| cAdvisor | 8080 | non publié | |
| Alloy (UI) | 12345 | non publié | |
| MySQL | 3306 | non publié | |

Le conflit que le lab ignore : Grafana et Express veulent tous les deux le port 3000. J'ai gardé Express sur 3000 **dans** le réseau Docker (la cible Prometheus reste `nodejs-backend:3000` comme dans le lab) et je l'ai publié sur 3001 côté hôte ; Grafana garde 3000.

## Instrumentation des trois API (étapes 4 à 6)

Choix commun : la clé API du lab 11 (exercice 2) est gardée sur `/api/**`, mais `/metrics`, `/actuator/prometheus`, `/health` et `/api/health` sont en dehors. Les scripts de charge envoient la clé lue dans `.env`. En option, si `METRICS_TOKEN` est défini, les trois endpoints de métriques exigent `Authorization: Bearer <jeton>` (comparaison en temps constant) et Prometheus l'envoie via `credentials_file` ; vide par défaut, puisque les ports ne sortent pas de 127.0.0.1. Le jeton n'est jamais journalisé.

### Spring Boot (`spring-api/`)

- `spring-boot-starter-actuator` (déjà présent) et `micrometer-registry-prometheus`, sans version explicite (BOM Boot 3.5.16).
- `application.yml` (j'ai remplacé `application.properties`) : `management.endpoints.web.exposure.include: health,metrics,prometheus`, `management.metrics.tags.application: spring-backend-api`, `management.metrics.distribution.percentiles-histogram.http.server.requests: true` (sinon pas de `_bucket` et `histogram_quantile` ne renvoie rien), `management.endpoint.health.show-details: never`. Pas de Spring Security dans le projet, donc rien à ouvrir ; l'exposition est limitée par le port lié à 127.0.0.1 et le jeton optionnel (`MetricsTokenFilter`).
- `ObservationConfig` : pas d'observation (ni métrique HTTP ni trace) pour `/actuator/**` et `/health`, sinon Tempo se remplissait d'une trace de scrape toutes les 10 s.
- Vérifié sur http://127.0.0.1:8080/actuator/prometheus : `jvm_memory_used_bytes{application="spring-backend-api",area="heap",id="Tenured Gen"}`, `http_server_requests_seconds_count{application="spring-backend-api",...}` et `http_server_requests_seconds_bucket` sont présents (test `ObservabilityTest` aussi).

### Node.js / Express (`express-api/`)

- `prom-client` 15 : `collectDefaultMetrics()` **sans** l'option `timeout` (supprimée), registre dédié avec le label `application="nodejs-backend-api"`.
- Compteur du lab `nodejs_http_requests_total{method,route,status}` + histogramme ajouté `nodejs_http_request_duration_seconds{method,route,status}` (buckets 5 ms à 5 s). Les deux sont enregistrés sur l'événement `finish` (le statut est connu).
- Label `route` : motif Express (`/api/products/:id`) et jamais `req.path` (une série par id sinon). Sans route trouvée : `unmatched`. Deux pièges rencontrés et corrigés : la route `/` d'un routeur monté donnait `/api/products/` (slash final retiré), et quand une erreur sort d'un routeur Express remet `req.baseUrl` à vide, le label devenait `/error` : un petit middleware `keepBaseUrl` mémorise le préfixe de montage.
- `GET /metrics` avec `Content-Type: text/plain; version=0.0.4`, `/metrics` lui-même n'est pas compté.
- Les métriques par défaut donnent `nodejs_eventloop_lag_seconds`, `process_cpu_seconds_total`, `process_resident_memory_bytes`, `nodejs_heap_size_used_bytes`.
- Chaque requête SQL est mesurée par `nodejs_sql_query_duration_seconds{query}` (`find_all`, `find_by_id`, `insert`... et `sales_by_category` pour l'exercice 1).

### Laravel (`laravel-api/`)

- Le paquet du lab (`mjonusa/laravel-prometheus-exporter`) et `App\Services\PrometheusMetricsService` n'existent pas ou ne sont pas fournis. J'utilise `promphp/prometheus_client_php` 2.15 avec le stockage **APCu** (`APCng`) : PHP-FPM lance plusieurs workers qui ne partagent pas leur mémoire, un stockage `InMemory` perdrait les compteurs entre deux requêtes. APCu est partagé entre les workers d'un même conteneur (Redis serait l'alternative avec plusieurs conteneurs). L'extension `apcu` est compilée dans l'image. Pour les tests PHPUnit (pas d'APCu sous Windows), `PROMETHEUS_STORAGE=memory`.
- `App\Http\Middleware\ObserveRequests`, middleware **global** enregistré dans `bootstrap/app.php` (`$middleware->append(...)`) : Laravel 12 n'a plus de `Kernel.php`. Il enregistre `laravel_http_requests_total{method,route,status}` et `laravel_http_request_duration_seconds` avec `route` = motif (`/api/products/{product}`), puis écrit la ligne de log JSON.
- `GET /metrics` déclarée dans le callback `then:` de `withRouting` : hors groupe `web` (pas de session ni CSRF) et hors middleware `api.key`. Réponse `text/plain; version=0.0.4`.
- `DB::listen` dans `AppServiceProvider` : histogramme `laravel_sql_query_duration_seconds{operation}` (select, insert, update, delete, other), jamais le SQL brut en label.
- Métriques PHP-FPM : la page de statut (`pm.status_path=/fpm-status`, accessible seulement depuis 127.0.0.1 dans le conteneur) est lue au moment du scrape et exposée en jauges `laravel_phpfpm_active_processes`, `idle`, `total`, `listen_queue`, `max_children_reached`, `accepted_connections`.
- Le conteneur `laravel-backend` fait tourner nginx (port 8000) et PHP-FPM (127.0.0.1:9000), les deux en `www-data` (non root). Plus de `artisan serve`. L'entrypoint attend MySQL, migre, met en cache config et routes, démarre nginx puis `php-fpm` au premier plan.

## Prometheus, PromQL et règles (étapes 7 et 8)

`observability/prometheus/prometheus.yml` : `scrape_interval: 10s`, `evaluation_interval: 10s`, jobs `spring-app` (`/actuator/prometheus` sur `spring-backend:8080`), `nodejs-app` (`/metrics`, `nodejs-backend:3000`), `laravel-app` (`/metrics`, `laravel-backend:8000`), `prometheus`, `cadvisor` (avec `metric_relabel_configs` qui ne garde que les séries utiles) et `alertmanager`. Chaque job d'API porte un label statique `app` (spring, node, laravel). `rule_files` et le bloc `alerting` pointent vers `alertmanager:9093`. Tous les services sont sur le réseau `monitoring-net`.

Validation :

```
$ promtool check config /etc/prometheus/prometheus.yml
  SUCCESS: 2 rule files found
 SUCCESS: /etc/prometheus/prometheus.yml is valid prometheus config file syntax
$ promtool check rules /etc/prometheus/rules/*.yml
Checking /etc/prometheus/rules/alerts.yml     SUCCESS: 3 rules found
Checking /etc/prometheus/rules/recording.yml  SUCCESS: 13 rules found
$ amtool check-config /etc/alertmanager/alertmanager.yml
Checking '/etc/alertmanager/alertmanager.yml'  SUCCESS
```

Status > Targets : les 6 cibles sont UP (capture `01-prometheus-targets-up.png`, sortie dans `docs/evidence/00-check-stack.txt`).

Les requêtes PromQL par app, les explications de `rate()`, `increase()`, `histogram_quantile()` et la sortie réelle sont dans [docs/PROMQL.md](docs/PROMQL.md). Les règles d'enregistrement `observability/prometheus/rules/recording.yml` unifient les trois API sous `app:http_requests:rate1m|rate5m`, `app:http_errors_5xx:rate5m`, `app:http_error_ratio:rate5m` et `app:http_request_duration_seconds:p95`, avec le label `app`.

## docker-compose.yml (étape 9)

- Services : `mysql`, `spring-backend`, `nodejs-backend`, `laravel-backend`, `prometheus`, `alertmanager`, `grafana`, `loki`, `alloy`, `tempo`, `cadvisor`, `webhook-receiver`, avec les noms de conteneurs exacts demandés.
- Pas de clé `version` ; lancement avec `docker compose up -d --build`.
- Healthchecks sur MySQL, les trois API, Prometheus, Grafana et cAdvisor ; les API attendent `mysql` en `service_healthy`. Loki 3.7 et Tempo 3.1 sont des images sans shell ni `wget` : pas de healthcheck interne possible, leur disponibilité est vérifiée par `GET /ready` et par la santé des datasources Grafana.
- `mem_limit` et `cpus` sur **tous** les services (Spring 768 Mo, Node 256 Mo, Laravel 256 Mo, MySQL 768 Mo, Prometheus 512 Mo, Tempo 512 Mo, Grafana et Loki 384 Mo, Alloy et cAdvisor 256 Mo, Alertmanager 128 Mo, webhook 64 Mo) : la limite sert aussi de référence à l'alerte mémoire.
- Grafana : `GF_SECURITY_ADMIN_USER` et `GF_SECURITY_ADMIN_PASSWORD` lus dans `.env` (syntaxe `${VAR:?message}` : le compose refuse de démarrer s'ils manquent), `GF_USERS_ALLOW_SIGN_UP=false`, `GF_AUTH_ANONYMOUS_ENABLED=false`.
- Volumes nommés : `mysql-data`, `prometheus-data`, `grafana-data`, `loki-data`, `tempo-data`, `alertmanager-data`, `alloy-data`.
- Rotation des logs Docker (`json-file`, 10 Mo x 3).
- Images épinglées, tags vérifiés sur Docker Hub et ghcr.io le jour du lab :

| Image | Tag |
|---|---|
| prom/prometheus | v3.17.0 |
| prom/alertmanager | v0.35.1 |
| grafana/grafana | 13.3.3 |
| grafana/loki | 3.7.11 |
| grafana/alloy | v1.22.1 |
| grafana/tempo | 3.1.2 |
| ghcr.io/google/cadvisor | v0.61.1 |
| grafana/k6 | 2.4.0 |
| mysql | 8.4 |
| python (webhook) | 3.13-alpine |

Loki 3.7, Tempo 3.1, Alloy 1.22 et Grafana 13.3 sont les versions stables du moment et fonctionnent ensemble (datasources toutes "OK", liens logs vers traces et traces vers logs testés). Je n'ai pas pris Loki 4.0 (encore en release candidate).

Tailles des images construites : `lab14/spring-backend` 426 Mo, `lab14/nodejs-backend` 360 Mo (OpenTelemetry auto-instrumentations pèse lourd), `lab14/laravel-backend` 192 Mo (nginx + PHP-FPM + APCu).

## Grafana : datasources et dashboards (étapes 10 à 12)

### Datasources provisionnées

Le lab fait cliquer dans "Configuration > Data Sources" : ce menu a bougé (Connections > Data sources dans Grafana 13) et des clics ne sont pas reproductibles. J'ai donc provisionné `observability/grafana/provisioning/datasources/datasources.yml` avec des uid fixes :

- `prometheus` : http://prometheus:9090, datasource par défaut ;
- `loki` : http://loki:3100, avec un champ dérivé `TraceID` (regex `"(?:trace_id|traceId)":"(\w+)"`) qui ouvre la trace dans Tempo ;
- `tempo` : http://tempo:3200, avec `tracesToLogsV2` (vers Loki) et `tracesToMetrics` (vers les règles unifiées).

Chemin manuel équivalent, si on veut le refaire à la main : Connections > Data sources > Add data source > Prometheus > URL `http://prometheus:9090` > Save & test.

Santé vérifiée par l'API (`GET /api/datasources/uid/<uid>/health`) :

```
prometheus : {"message":"Successfully queried the Prometheus API.","status":"OK"}
loki : {"message":"Data source successfully connected.","status":"OK"}
tempo : {"message":"Data source is working","status":"OK"}
```

### Dashboards

Provisionnés depuis `observability/grafana/dashboards/*.json` (fournisseur de fichiers, dossier "Projet Backend - Observabilité", uid stables, variable `datasource`, unités et seuils) :

| Fichier | uid | Contenu |
|---|---|---|
| `spring-backend-overview.json` | `spring-backend-overview` | Stat requêtes totales `sum(http_server_requests_seconds_count{application="spring-backend-api"})`, débit, part de 5xx, état du scrape ; heap `jvm_memory_used_bytes{application="spring-backend-api",area="heap"}` en octets ; débit et p95 par route ; 5xx par route et exception ; CPU (`process_cpu_usage`) ; mémoire du conteneur et limite (cAdvisor) ; threads, GC, HikariCP ; logs Loki |
| `nodejs-backend-overview.json` | `nodejs-backend-overview` | Débit par route, cumul par statut `sum(nodejs_http_requests_total) by (status)`, p95, event loop lag (`nodejs_eventloop_lag_seconds`), CPU du process, heap et RSS, exercice 1 (p95 et moyenne SQL par requête), mémoire du conteneur et pourcentage de la limite, logs |
| `laravel-backend-overview.json` | `laravel-backend-overview` | Débit par route, codes HTTP, temps SQL moyen (`laravel_sql_query_duration_seconds`), p95 et moyenne HTTP, workers PHP-FPM, CPU et mémoire du conteneur (cAdvisor), logs |
| `observabilite-overview.json` | `observabilite-overview` | Les trois apps côte à côte avec les règles `app:*` (variable `app`), alertes actives, mémoire des conteneurs en % de la limite, panneau de corrélation métriques/logs (datasource Mixed), logs d'erreur des trois API |

`GF_DASHBOARDS_DEFAULT_HOME_DASHBOARD_PATH` ouvre directement l'overview à la connexion. J'ai vérifié par l'API `/api/search` que les quatre dashboards sont bien chargés dans le bon dossier, et visuellement (captures 02, 03, 04, 07) qu'ils affichent des données.

## Logs : Loki, Alloy, logs JSON, LogQL (étapes 13 à 15)

### Loki et Alloy

- `observability/loki/loki-config.yaml` : mode monolithique, stockage `filesystem` dans le volume, schéma `v13` + index `tsdb` (celui recommandé en Loki 3.x), rétention 168 h appliquée par le compacteur.
- Promtail est déprécié par Grafana : j'utilise **Grafana Alloy** (`observability/alloy/config.alloy`) : `discovery.docker` (filtré sur le projet compose `lab14` pour ne pas aspirer les conteneurs des autres labs), `discovery.relabel` qui crée `container_name` et `compose_service`, `loki.source.docker`, un `loki.process` qui ajoute un label `level` (faible cardinalité) depuis le JSON, puis `loki.write` vers `http://loki:3100/loki/api/v1/push`.
- Alloy lit le socket Docker `/var/run/docker.sock` monté **en lecture seule**. Attention : même en lecture seule, l'accès au socket Docker donne des droits très larges sur la machine (lister les conteneurs, lire leurs variables d'environnement...). C'est acceptable pour un lab local, pas en production où on lirait plutôt les fichiers de logs ou on passerait par un collecteur dédié.

### Logs JSON structurés (étape 14)

Le module `./logger` du lab n'est jamais fourni et logge au **début** de la requête, donc sans le statut. Dans les trois API, une ligne JSON est écrite **à la fin** de chaque requête avec : méthode, route (motif), path, statut, durée en ms, identifiant de requête et, quand il existe, l'identifiant de trace. Pas de corps de requête, pas d'en-têtes, pas de jeton. Le lab loggue l'IP : j'ai choisi de **ne pas** la journaliser (donnée personnelle au sens du RGPD, sans utilité pour le diagnostic ici).

- Node : `pino` (`src/observability/logger.js`), niveau en texte (`"level":"error"`), l'instrumentation OpenTelemetry de pino ajoute `trace_id` et `span_id`.
- Spring : logs JSON natifs de Spring Boot 3.5 (`logging.structured.format.console: ecs`) ; `RequestLoggingFilter` ajoute `method`, `route`, `path`, `status`, `duration_ms` en key-values SLF4J ; `traceId` et `spanId` viennent du MDC de Micrometer Tracing. Les exceptions non gérées (la `NullPointerException` du scénario) sortent avec la pile dans `error.stack_trace`.
- Laravel : canal `stderr` de Monolog avec mon formateur `App\Logging\JsonLineFormatter` (une ligne JSON à plat, champs du contexte au premier niveau), configuré par `LOG_STDERR_FORMATTER` ; la sortie des workers PHP-FPM est recopiée telle quelle (`catch_workers_output=yes`, `decorate_workers_output=no`, `log_limit=8192`).

### LogQL (étape 15)

Les exemples du lab supposent des labels et un texte qui n'existent pas (`|= "status=500"` ne correspond à rien dans du JSON). Les requêtes corrigées, testées contre Loki, avec un échantillon réel de sortie, sont dans [docs/LOGQL.md](docs/LOGQL.md). L'onglet Explore montre les logs des trois apps (capture `05-loki-explore-logs.png`).

## Traces : Tempo et OpenTelemetry (étape 16)

- Le snippet Tempo du lab publie seulement 4317 sans configuration, Tempo ne démarre pas correctement. `observability/tempo/tempo.yaml` : récepteurs OTLP gRPC 4317 et HTTP 4318, `http_listen_port: 3200`, stockage local dans le volume `tempo-data`, lancé avec `-target=all -config.file=...` (mode single-binary de Tempo 3, sans Kafka).
- Spring : `micrometer-tracing-bridge-otel` + `opentelemetry-exporter-otlp` (versions gérées par Boot), export activé par `MANAGEMENT_OTLP_TRACING_ENDPOINT=http://tempo:4318/v1/traces`, nom de service `spring-backend`.
- Node : `tracing.js` chargé avant l'application (`node --require ./tracing.js server.js`) avec `@opentelemetry/sdk-node`, `@opentelemetry/auto-instrumentations-node` (http, express, mysql2, pino...) et l'exporteur OTLP gRPC vers `http://tempo:4317`. Le SDK ne démarre que si `OTEL_EXPORTER_OTLP_ENDPOINT` est défini (pas pendant les tests).
- Laravel : tracing **hors périmètre** (optionnel dans le lab) ; ses logs ont un `request_id` mais pas de `trace_id`.
- Échantillonnage à 100 % (`always_on` côté Node, probabilité 1.0 côté Spring) : c'est bien pour un lab, en production on échantillonne beaucoup moins (1 à 10 %, ou échantillonnage en queue sur les erreurs).
- Vérifié : une requête `GET /api/products/1` sur Node produit une trace de 15 spans dans Tempo (middlewares Express, handler, requête mysql2), et depuis le log Loki le champ dérivé `TraceID` ouvre cette trace (capture `06-tempo-trace.png`).

## Alerting (étape 17)

Le lab écrit une alerte Grafana avec `http_requests_total`, métrique qu'aucune app n'expose. J'ai mis en place les deux couches.

**(a) Prometheus + Alertmanager** (`observability/prometheus/rules/alerts.yml`, `observability/alertmanager/alertmanager.yml`) :

| Alerte | Expression | for | Sévérité |
|---|---|---|---|
| `HighErrorRate` | `app:http_error_ratio:rate5m > 0.05` (une alerte par app grâce à la règle unifiée) | 5m | critical |
| `ServiceDown` | `up{job=~"spring-app|nodejs-app|laravel-app|cadvisor|alertmanager"} == 0` | 30s | critical |
| `HighLatencyP95` | `app:http_request_duration_seconds:p95 > 0.5` | 5m | warning |

Chaque alerte a `summary`, `description` et un texte `runbook` (étapes de diagnostic). Alertmanager envoie tout au récepteur `webhook-local` (`send_resolved: true`, `group_wait` 10 s) ; une règle d'inhibition évite `HighErrorRate` quand `ServiceDown` est déjà active pour la même app. Un récepteur Slack est donné en commentaire avec `api_url_file` (l'URL secrète resterait dans un fichier non versionné).

**(b) Alerte Grafana pour l'exercice 2**, provisionnée en code (`observability/grafana/provisioning/alerting/`) : règle `ContainerMemoryAbove85` = `container_memory_working_set_bytes / container_spec_memory_limit_bytes > 0.85` pendant 2 minutes, par conteneur (spring-backend, nodejs-backend, laravel-backend, mysql), point de contact webhook `http://webhook-receiver:5001/grafana` et politique de notification.

Le récepteur `webhook-receiver` (`observability/webhook/receiver.py`, Python sans dépendance) écrit chaque alerte en JSON sur stdout (donc aussi visible dans Loki) et garde les 200 dernières pour la page http://127.0.0.1:5001.

Validation : `promtool check rules` (3 + 13 règles, SUCCESS), `amtool check-config` (SUCCESS), et toutes les alertes ont réellement atteint le webhook pendant les scénarios (voir ci-dessous).

## Scénarios de validation (étape 18)

Chaque script affiche ce qu'il fait et ce qu'il faut regarder, enregistre les preuves (sorties de requêtes, JSON des API Prometheus et Alertmanager) dans `docs/evidence/` et prend les captures d'écran au moment où l'alerte est active. Ils se lancent avec Git Bash sous Windows ou bash sous Linux, la stack démarrée.

| Script | Ce qu'il fait |
|---|---|
| `scripts/00-check-stack.sh` | conteneurs, cibles, endpoints de métriques, santé des datasources, dashboards, Loki, Tempo |
| `scripts/01-load-test.sh` | k6 `constant-arrival-rate` 100 req/s pendant 3 min sur `GET /api/products` de Node |
| `scripts/02-error-500.sh` | k6 : 6 req/s normales + 1 req/s sur l'endpoint de debug, sur les trois API, 8 min ; Loki, puis `HighErrorRate` jusqu'au webhook, puis résolution |
| `scripts/03-service-down.sh` | `docker stop laravel-backend`, `ServiceDown`, redémarrage, résolution |
| `scripts/04-memory-85.sh` | exercice 2 : remplit la mémoire de nodejs-backend jusqu'à plus de 85 % de sa limite |
| `scripts/05-sql-exercise.sh` | exercice 1 : seed de 200 000 lignes et charge sur l'endpoint SQL lourd |

Endpoints de debug : `GET /api/debug/npe` (Spring, vraie `NullPointerException`), `GET /api/debug/error` (Node et Laravel), `POST|DELETE /api/debug/memory` (Node). Ils ne sont montés que si `ENABLE_DEBUG_ENDPOINTS=true` : faux par défaut dans le code (tests unitaires à l'appui), vrai seulement dans le compose du lab, avec un commentaire qui interdit de l'activer en production. Ils restent en plus derrière la clé API.

### Résultats réels des scénarios (14 décembre 2026, heures UTC)

**Scénario 1, charge 100 req/s sur Node** (`docs/evidence/01-load-test.txt`, passages précédents dans `01-load-test-passage1.txt` et `01-load-test-passage2.txt`). Je l'ai lancé trois fois :

| Passage | Débit servi (k6) | Pic `app:http_requests:rate1m` | Latence k6 moyenne / p95 | Échecs | Itérations abandonnées |
|---|---|---|---|---|---|
| 1 (08:45) | 6641 requêtes, 35,3 req/s | environ 43,5 req/s | 5,45 s / 7,88 s | 0,03 % | 11360 |
| 2 (10:00) | 10720 requêtes, 59,2 req/s | 77,3 req/s | 3,17 s / 4,67 s | 0 % | 7281 |
| 3 (10:06) | 10339 requêtes, 56,9 req/s | 65,7 req/s | 3,41 s / 4,69 s | 0 % | 7661 |

Le dashboard Node montre bien la montée du débit sur `/api/products` (capture 03, prise pendant le passage 3), le p95 qui passe d'environ 80 ms à près de 5 s, le CPU du process à environ 0,93 cœur et un lag d'event loop p99 de 0,5 à 1,3 s. **L'API n'a pas tenu les 100 req/s** : k6 atteint sa limite de 200 VU et abandonne les itérations restantes. J'ai cherché pourquoi :
- la machine est partagée avec d'autres projets Docker qui tournent en même temps ; la VM Docker avait un load average de 14 à 17 sur 8 vCPU pendant le passage 1 (4,6 avant le passage 2), une simple boucle shell de 300 000 itérations y prenait 4,9 s ;
- à 50 req/s, le même service sans OpenTelemetry (conteneur temporaire `node-notrace`, `OTEL_SDK_DISABLED=true`) répondait en 241 ms de moyenne (p95 1,24 s) contre 1,0 s (p95 3,81 s) avec les traces : l'instrumentation à 100 % coûte cher sur un seul cœur ;
- la requête `find_all` attend dans le pool MySQL (p95 SQL 2,28 s pendant la charge alors qu'elle prend quelques ms à vide).

Effets réels observés pendant la charge, utiles pour la démonstration : `HighLatencyP95` (Node) est passée en firing (08:52:40, puis 10:01:39) et a atteint le webhook ; au passage 1 un scrape de Node a dépassé son timeout, d'où un `ServiceDown` Node de 23 s (08:47:17 à 08:47:40).

**Scénario 2, erreurs 500** (`docs/evidence/02-error-500.txt`, `02-prometheus-alerts.json`, `02-alertmanager-alerts.json`). k6 à 6 req/s normales + 1 req/s d'erreur par API pendant 8 min, à partir de 08:55:43 : 10040 requêtes, 14,30 % en échec.
- Les logs d'erreur des trois API sont dans Loki moins de 30 s après le début (ligne `status:500` Node et Laravel, `NullPointerException` Spring avec sa pile).
- Part d'erreurs `app:http_error_ratio:rate5m` : node 0,143, laravel 0,143, spring 0,145 (seuil 0,05).
- `HighErrorRate` : pending à 08:56:19 (node, laravel) et 08:56:29 (spring), firing 5 min plus tard (09:01:19 et 09:01:29), reçue par le webhook à 09:01:39 et 09:01:49.
- Résolution : notifications `resolved` à 09:09:09 et 09:09:18, soit environ 5 min 30 s après la fin du trafic d'erreurs (k6 terminé vers 09:03:45), le temps que la fenêtre de 5 min se vide.

**Scénario 3, arrêt de Laravel** (`docs/evidence/03-service-down.txt`, `03-prometheus-alerts.json`, `03-alertmanager-alerts.json`). `docker stop laravel-backend` à 09:10:41 : `up{job="laravel-app"}` passe à 0, `ServiceDown` pending à 09:10:49, firing environ 50 s après l'arrêt, webhook à 09:11:38. Après `docker start`, conteneur healthy, `up` revient à 1 et la notification `resolved` arrive à 09:13:38.

## Exercices (étape 19)

### Exercice 1 : histogramme SQL sur une requête lourde

- `express-api/scripts/seed-sales.js` remplit la table `sales` avec 200 000 lignes (générateur pseudo-aléatoire déterministe, 26,8 s).
- `GET /api/stats/sales-by-category?days=365` : `GROUP BY` par catégorie avec `LEFT JOIN` sur `products`, chiffre d'affaires, panier moyen, nombre de produits.
- Mesure avec `nodejs_sql_query_duration_seconds{query="sales_by_category"}` (label à faible cardinalité, un nom fixe par requête, buckets jusqu'à 30 s), affiché dans le dashboard Node (panneaux "Exercice 1 : duree SQL p95 par requete" et "Exercice 1 : duree SQL moyenne et debit").
- Mesures réelles (`docs/evidence/05-sql-exercise.txt`) : la requête seule prend 1,4 à 2,2 s dans MySQL, un `curl` 1,47 s. k6 avec 1 utilisateur séquentiel pendant 2 min : 28 requêtes, 100 % OK, moyenne 3,37 s, médiane 2,68 s, p95 5,89 s, max 11,57 s. Côté Prometheus : 29 exécutions, moyenne 3,30 s, p50 2,78 s, p95 9,6 s (interpolé dans le bucket 5 à 10 s, donc moins précis que k6).
- Premier essai à 2 req/s : MySQL saturé (moyenne 76 s, 40 timeouts), les requêtes s'empilaient. J'ai gardé 1 VU séquentiel et j'ai élargi les buckets jusqu'à 30 s. Cette requête a déclenché pour de vrai `HighLatencyP95` sur Node (09:39:34, résolue 09:44:59).

### Exercice 2 : alerte mémoire au dessus de 85 % pendant 2 minutes

`scripts/04-memory-85.sh` alloue 10 Mo toutes les 16 s dans `nodejs-backend` (limite 256 Mo) via `POST /api/debug/memory`, jusqu'à dépasser 0,92 de la limite, attend l'alerte Grafana, prend les captures puis libère la mémoire (`docs/evidence/04-memory-85.txt`). Deux passages réels :

| Passage | Ratio avant / après | Grafana `Alerting` | Webhook firing | Résolution |
|---|---|---|---|---|
| 1 (09:14:55) | 0,209 / 0,920 | 09:22:30 | 09:22:40 | 09:25:10 (ratio 0,142) |
| 2 (09:40:16) | 0,159 / 0,941 | 09:50:50 | 09:51:02 | 09:56:00 (ratio 0,093) |

Après `DELETE /api/debug/memory`, V8 libère les buffers mais le RSS ne redescend pas (0,94 de la limite) : le script redémarre alors le conteneur, ce qui est aussi ce qu'on ferait en production. Ce redémarrage a lui-même provoqué un `ServiceDown` Node le temps que le conteneur revienne.

### Exercice 3 : logs texte contre logs JSON

Réponse argumentée avec des mesures réelles dans [docs/REFLEXION.md](docs/REFLEXION.md) (benchmark `scripts/log-format-benchmark.py`, résultat dans `docs/evidence/06-log-format-benchmark.txt`).

## Captures d'écran

Prises par `scripts/capture-screenshots.py` (Playwright, Chromium headless, connexion à Grafana avec les identifiants du `.env`) **pendant** les scénarios, au moment où l'alerte était active. Aucune image n'est retouchée ou fabriquée.

| Fichier | Moment de la capture |
|---|---|
| `01-prometheus-targets-up.png` | Status > Targets, les 6 cibles UP (08:43) |
| `02-grafana-spring-dashboard.png` | dashboard Spring avec trafic (08:44) |
| `03-grafana-node-dashboard.png` | dashboard Node **pendant** la charge k6 du passage 3 du scénario 1 (10:09) |
| `04-grafana-laravel-dashboard.png` | dashboard Laravel avec trafic (08:44) |
| `05-loki-explore-logs.png` | Explore Loki, logs des trois API (08:45) |
| `06-tempo-trace.png` | trace Node de 15 spans dans Tempo (08:45) |
| `07-alert-high-error-rate-firing-prometheus.png`, `-alertmanager.png`, `-grafana.png`, `-webhook.png`, `07-alert-high-error-rate-overview-dashboard.png` | `HighErrorRate` en firing sur les trois API (09:02 à 09:03) |
| `08-alert-service-down-laravel-prometheus.png`, `-targets.png`, `-alertmanager.png` | Laravel arrêté, `ServiceDown` en firing (09:12 à 09:13) |
| `09-alert-memory-85-grafana.png`, `09-alert-memory-85-webhook.png` | `ContainerMemoryAbove85` en Alerting et notification reçue (09:52 à 09:53) |
| `09-alert-memory-85-dashboard-historique.png` | panneau "Pourcentage de la limite mémoire" de Node sur 09:12 à 09:58 : les deux pics au dessus de 85 % (**prise après l'épisode**, sur la plage historique, la capture prise pendant l'alerte montrait encore l'écran de chargement) |
| `10-alert-resolved-prometheus.png`, `10-alert-resolved-webhook.png` | après redémarrage de Laravel, alerte inactive et notifications `resolved` (09:14) |

## Livrables et grille de notation (étape 20)

- (a) sources complètes des trois API instrumentées : `spring-api/`, `express-api/`, `laravel-api/` ;
- (b) `docker-compose.yml` complet ;
- (c) `observability/prometheus/prometheus.yml`, `observability/prometheus/rules/`, `observability/alertmanager/alertmanager.yml` ;
- (d) dashboards exportés en JSON : `observability/grafana/dashboards/` ;
- (e) ce README ;
- (f) `scripts/make-archive.sh` produit `lab14.zip` (sans `node_modules`, `vendor`, `target`, `.git`, `.env`, volumes, logs) puis vérifie qu'aucune valeur secrète du `.env` ne s'y trouve. Exécuté le 14 décembre 2026 : 218 fichiers, 2,2 Mo, dont les 4 dashboards JSON et les 19 captures ; aucun fichier interdit, aucune valeur du `.env` retrouvée. Le zip n'est pas versionné (il est dans `.gitignore`), il se régénère avec le script.

| Critère (20 points) | Points | Fichiers |
|---|---|---|
| Instrumentation des 3 API | 5 | Spring : `spring-api/pom.xml`, `src/main/resources/application.yml`, `observability/RequestLoggingFilter.java`, `MetricsTokenFilter.java`, `ObservationConfig.java`, `web/DebugController.java`, `ObservabilityTest.java`. Node : `express-api/src/observability/metrics.js`, `logger.js`, `tracing.js`, `app.js`, `src/routes/debug.js`, `src/routes/stats.js`, `test/products.test.js`. Laravel : `laravel-api/app/Observability/PrometheusMetrics.php`, `app/Http/Middleware/ObserveRequests.php`, `app/Http/Controllers/MetricsController.php`, `app/Providers/AppServiceProvider.php` (DB::listen), `app/Logging/JsonLineFormatter.php`, `bootstrap/app.php`, `Dockerfile`, `docker/`, `tests/Feature/ObservabilityTest.php` |
| Prometheus + Compose | 5 | `docker-compose.yml`, `.env.example`, `observability/prometheus/prometheus.yml`, `rules/recording.yml`, `rules/alerts.yml`, `observability/alertmanager/alertmanager.yml`, `docs/evidence/00-check-stack.txt`, capture 01 |
| Dashboards Grafana + PromQL | 5 | `observability/grafana/dashboards/*.json` (4 dashboards), `observability/grafana/provisioning/`, `docs/PROMQL.md`, `docs/evidence/promql-output.txt`, captures 02, 03, 04, 07 |
| Loki + scénarios de validation | 5 | `observability/loki/`, `observability/alloy/config.alloy`, `docs/LOGQL.md`, `docs/evidence/logql-output.txt`, `scripts/01` à `05`, `scripts/k6/`, `docs/evidence/0*.txt` et `*.json`, captures 05 à 10, `docs/REFLEXION.md` |

## État des 21 étapes

| Étape | Contenu | État |
|---|---|---|
| 1 | Prérequis (Docker, Compose v2, k6 en image, ports libres) | OK |
| 2 et 3 | Concepts, architecture, schéma Mermaid, conflit de port 3000 | OK, corrigé (Express publié sur 3001) |
| 4 | Spring : Actuator, Micrometer Prometheus, histogrammes | OK |
| 5 | Node : prom-client, labels de route, histogramme ajouté | OK, corrigé (timeout, cardinalité) |
| 6 | Laravel : promphp + APCu, middleware, /metrics, SQL | OK, corrigé (paquet du lab remplacé) |
| 7 | prometheus.yml (6 jobs, règles, alerting) | OK, promtool SUCCESS, 6 cibles UP |
| 8 | PromQL réécrit + règles unifiées `app:*` | OK, corrigé, sortie réelle dans `docs/PROMQL.md` |
| 9 | Compose complet, limites mémoire, ports en 127.0.0.1, secrets dans `.env` | OK, corrigé |
| 10 | Datasources provisionnées (uids fixes, liens logs/traces) | OK, santé vérifiée par l'API |
| 11 et 12 | 4 dashboards JSON provisionnés | OK |
| 13 | Loki + Alloy (Promtail remplacé) | OK, ajouté |
| 14 | Logs JSON structurés dans les trois API | OK, corrigé (log à la fin de la requête) |
| 15 | LogQL | OK, corrigé, sortie réelle dans `docs/LOGQL.md` |
| 16 | Tempo + OpenTelemetry (Spring, Node) | OK ; Laravel hors périmètre (optionnel) |
| 17 | Alertes Prometheus/Alertmanager + alerte Grafana mémoire | OK, promtool et amtool SUCCESS |
| 18 | 3 scénarios scriptés avec preuves | OK ; scénario 1 limité à environ 60 req/s par la machine (voir plus haut) |
| 19 | Exercices SQL, mémoire, réflexion | OK, mesures réelles |
| 20 | Livrables, grille, archive, captures | OK |
| 21 | Suite (OAuth2/OIDC, Kubernetes, SLO, routage) | OK |

## Problèmes connus du lab et corrections

| # | Problème dans l'énoncé | Correction |
|---|---|---|
| 1 | Grafana (3000) et Express (3000) sur le même port | Express reste sur 3000 dans le réseau Docker (cible `nodejs-backend:3000`), publié sur 3001 ; Grafana sur 3000 |
| 2 | `docker-compose` (v1) et clé `version` obsolète | `docker compose` (v2) partout, pas de clé `version` |
| 3 | Mot de passe Grafana `admin` en dur | `GF_SECURITY_ADMIN_USER/PASSWORD` lus dans `.env` (obligatoires), inscription et anonyme désactivés |
| 4 | Compose avec seulement Prometheus et Grafana, sans apps, Loki, Tempo, Alloy ni réseau commun | Compose complet (12 services) sur le réseau `monitoring-net` |
| 5 | PromQL et alertes sur `http_request_duration_seconds` et `http_requests_total`, qui n'existent pas | Requêtes réécrites par app (`docs/PROMQL.md`), règles unifiées `app:*`, alertes sur ces règles |
| 6 | `collectDefaultMetrics({ timeout: 5000 })`, option supprimée | `collectDefaultMetrics({ register })` |
| 7 | Label `req.path` : une série par id | Motif de route `req.route.path` + préfixe de montage, `unmatched` sinon, statut en chaîne |
| 8 | Paquet Laravel non fiable et `PrometheusMetricsService` jamais fourni ; PHP-FPM sans stockage partagé | `promphp/prometheus_client_php` + APCu (`APCng`), service `App\Observability\PrometheusMetrics` écrit |
| 9 | Histogramme Spring non activé, `histogram_quantile` vide | `percentiles-histogram.http.server.requests: true` |
| 10 | Tempo sans configuration | `observability/tempo/tempo.yaml` (OTLP 4317/4318, 3200, stockage local) |
| 11 | Promtail déprécié ; accès au socket Docker et relabeling non traités | Alloy, socket en lecture seule (risque documenté), relabeling `container_name` / `compose_service` |
| 12 | Module `./logger` jamais fourni, log au début de la requête | pino, une ligne JSON à la fin de la requête avec le statut et la durée |
| 13 | LogQL `|= "status=500"` ne correspond pas à du JSON | `| json | status="500"` ou `|= "\"status\":500"` |
| 14 | Chemins de menus Grafana obsolètes | Datasources, dashboards et alerting provisionnés en fichiers |
| 15 | Alerte mémoire impossible sans limite mémoire ni cAdvisor | `mem_limit` sur chaque service + cAdvisor (montages pour Docker Desktop, voir plus bas) |
| 16 | Route `NullPointerException` dangereuse si laissée active | `ENABLE_DEBUG_ENDPOINTS`, faux par défaut, derrière la clé API, testé |
| 17 | Ports de monitoring et `/metrics` exposés | Tous les ports liés à 127.0.0.1, cAdvisor/MySQL/Alloy non publiés, jeton optionnel `METRICS_TOKEN` |

Problèmes supplémentaires rencontrés pendant le lab :

| Problème | Ce que j'ai fait |
|---|---|
| Images Loki 3.7 et Tempo 3.1 sans shell : un healthcheck `wget` échoue | Pas de healthcheck interne pour ces deux services, Alloy dépend de Loki en `service_started`, disponibilité vérifiée par `/ready` et Grafana |
| Express : label `/api/products/` (slash final) et `/error` au lieu de `/api/debug/error` quand une erreur sort du routeur | Slash retiré, middleware `keepBaseUrl` ; test Mocha ajouté |
| Spring : une trace Tempo par scrape Prometheus et par healthcheck | `ObservationPredicate` qui ignore `/actuator/**` et `/health` |
| Laravel loggue le niveau `warning` (Monolog), Node `warn` | Le panneau de logs d'erreur filtre `level=~"error|warn|warning"` |
| `php artisan test` affiche des avertissements `file_get_contents` liés au chemin accentué du dossier sous Windows (Collision) | Tests lancés avec `php vendor/bin/phpunit` : 12 tests, 55 assertions, OK |
| Après la fin du trafic d'erreurs, `app:http_error_ratio:rate5m` reste à 14 % (numérateur et dénominateur décroissent ensemble) | Normal : l'alerte se résout quand la fenêtre de 5 min ne contient plus de requêtes (ou dès qu'il y a de nouveau du trafic sain). Mesuré : résolution environ 5 min 30 s après la fin |
| `python3` sous Windows est un raccourci du Microsoft Store qui ne fait rien | Les scripts testent `python3 -c ""` et se rabattent sur `python` |

## Ce qui n'a pas pu être fait ou mesuré proprement

- **100 req/s non atteints au scénario 1** : la machine fait tourner d'autres projets Docker en même temps, la VM était très chargée ; Node plafonne vers 60 req/s avec les traces à 100 %. Les chiffres sont ceux mesurés, je ne les ai pas arrangés. Sur une machine libre, ou avec un échantillonnage de traces plus faible, il faudrait relancer `scripts/01-load-test.sh`.
- **Pas de traces pour Laravel** : optionnel dans le lab, ses logs portent un `request_id` mais pas de `trace_id`.
- **Capture 09 du dashboard** : prise après l'épisode, sur la plage horaire historique (voir le tableau des captures) ; les captures 09 de Grafana et du webhook, elles, ont été prises pendant que l'alerte était active.
- **Slack ou Discord** : pas testé (pas de compte ni d'URL de webhook) ; seul l'exemple en commentaire est fourni, tout passe par le récepteur local.
- Les temps grep et jq de l'exercice 3 sont mesurés dans un conteneur sur cette même VM chargée : les valeurs absolues sont à prendre avec prudence, les ordres de grandeur entre outils restent comparables.

## Suite (étape 21)

- **OAuth2 et OpenID Connect pour les microservices** : remplacer la clé API partagée par des jetons JWT émis par un serveur d'identité (Keycloak par exemple), avec Spring Security Resource Server, une vérification JWKS côté Node et Laravel ; Grafana pourrait aussi utiliser le même fournisseur (`auth.generic_oauth`).
- **Déploiement Kubernetes** : kube-prometheus-stack (Prometheus Operator, `ServiceMonitor` au lieu des `static_configs`), Loki et Tempo en Helm, Alloy en DaemonSet qui lit les logs des pods sans socket Docker, limites mémoire en `resources.limits`.
- **SLO et budgets d'erreur** : par exemple 99,5 % de requêtes non 5xx sur 30 jours ; les règles `app:http_errors_5xx` et `app:http_requests` donnent déjà le SLI, il resterait des alertes de "burn rate" multi-fenêtres (1 h et 6 h) plutôt qu'un seuil fixe de 5 %.
- **Routage des alertes** : routes Alertmanager par sévérité et par équipe (`critical` vers une astreinte, `warning` vers un canal), silences pendant les déploiements, regroupement ; côté Grafana, politiques de notification imbriquées par label.
