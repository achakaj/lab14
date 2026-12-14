# Question de réflexion : logs texte ou logs JSON structurés ?

> Quels sont les compromis entre des logs texte non structurés et des logs JSON structurés (taille de stockage, coût d'ingestion et de parsing, facilité de requête, cardinalité des labels dans Loki, lisibilité, outillage) ?

Pour ne pas répondre seulement « de mémoire », j'ai mesuré. `scripts/log-format-benchmark.py` génère les **mêmes 10 000 événements de requête HTTP** (méthode, route, chemin, statut, durée, request_id, trace_id) dans deux formats :

- texte : `2026-12-14T10:10:00.000Z INFO  [nodejs-backend] GET /api/products/42 status=200 duration=21.3ms request_id=... trace_id=...`
- JSON : `{"time":"...","level":"info","service":"nodejs-backend","msg":"request","method":"GET","route":"/api/products/:id","path":"/api/products/42","status":200,"duration_ms":21.3,"request_id":"...","trace_id":"..."}`

Il mesure ensuite les tailles, le temps de recherche de tous les événements en statut 500 avec grep et jq, puis pousse les deux fichiers dans le Loki de la stack et les interroge en LogQL. Résultat complet : [evidence/06-log-format-benchmark.txt](evidence/06-log-format-benchmark.txt) (exécution du 14 décembre 2026 à 10:30 UTC, 298 événements 500 attendus).

## Les mesures

| Mesure | Texte | JSON |
|---|---|---|
| Taille brute | 1 687 386 octets (1,65 Mo) | 2 761 838 octets (2,70 Mo), **+63,7 %** |
| Taille gzip | 431 716 octets | 442 097 octets, **+2,4 %** |
| Taux de compression gzip | 3,9x | 6,2x |
| Recherche des 500 avec grep (temps par exécution) | 80,4 ms | 178,8 ms (`grep '"status":500'`) |
| Recherche des 500 avec jq (vrai parsing) | impossible sans regex | 252,6 ms |
| LogQL, filtre de ligne | 48,7 ms (`|= " status=500 "`) | 42,6 ms (`|= "\"status\":500"`) |
| LogQL, parseur `| json | status="500"` | sans objet | 49,3 ms |
| Lignes trouvées | 298 | 298 dans tous les cas |

grep et jq tournent dans le même conteneur `alpine:3.22`, sur des fichiers copiés dans le conteneur (médiane de 5 mesures de 10 exécutions). Les requêtes LogQL sont des `sum(count_over_time(...[1h]))` (médiane de 5 appels HTTP). La VM Docker de ma machine était très chargée par d'autres projets, donc je regarde surtout les rapports entre les valeurs, pas les millisecondes absolues. Un premier essai qui lisait les fichiers à travers le montage Windows donnait 3 à 4 s pour grep : il mesurait le montage, pas l'outil, je l'ai écarté.

## Ce que j'en conclus

**Stockage.** En brut, le JSON est nettement plus gros (+64 %) : chaque ligne répète les noms de champs (`"method":`, `"status":`, `"duration_ms":`...). Mais cette répétition est exactement ce que la compression élimine : après gzip l'écart tombe à +2,4 %. Loki stocke ses chunks compressés (snappy ou gzip), donc le coût disque réel du JSON est faible. Le surcoût reste visible sur le réseau entre l'agent et Loki si l'envoi n'est pas compressé, et dans la limite d'ingestion de Loki, qui compte les octets bruts.

**Ingestion et parsing.** Un log texte ne coûte presque rien à produire, mais il faut le parser plus tard avec des expressions régulières fragiles : un espace ou un champ en plus dans le message casse la regex. Le JSON coûte un peu plus à écrire (sérialisation) mais se parse de façon fiable, sans dépendre de l'ordre des champs. Dans la stack, Alloy ne fait qu'une étape `json` pour extraire le niveau et en faire un label ; pour du texte j'aurais dû écrire une regex par format d'application (Spring, Node et Laravel n'écrivent pas leurs logs texte de la même façon).

**Facilité de requête.** C'est là que le JSON gagne vraiment. Avec grep sur du texte, la recherche est rapide (80 ms) mais approximative : `grep 500` trouve aussi une durée de 500 ms ou un id qui contient 500 ; il faut donc écrire `' status=500 '` avec les espaces et espérer que le format ne change jamais. Sur du JSON, jq fait une vraie comparaison typée (`.status == 500`) et permet des requêtes que grep ne sait pas faire (`duration_ms > 100`, regroupement par route) ; il est plus lent (253 ms contre 80 ms) parce qu'il parse chaque ligne. Dans Loki, la différence de temps disparaît presque : filtre de ligne 43 à 49 ms, parseur `| json` 49 ms, car Loki commence par sélectionner les flux par labels puis parcourt les chunks en parallèle. En revanche `| json | status="500"` donne des champs typés utilisables ensuite (`| duration_ms > 100`, `sum by (route)`, `unwrap duration_ms` pour un quantile calculé depuis les logs), ce qui est impossible proprement avec du texte. C'est ce que j'utilise dans `docs/LOGQL.md` et dans le panneau de corrélation du dashboard.

**Cardinalité des labels dans Loki.** Structurer les logs ne veut pas dire transformer chaque champ en label. Loki indexe seulement les labels ; chaque combinaison de labels crée un flux. Si je mettais `path`, `request_id` ou `trace_id` en label, j'aurais des milliers de flux minuscules, un index énorme et des requêtes lentes. Dans la stack, je garde peu de labels à faible cardinalité (`container_name`, `compose_service`, `level`) et tout le reste reste dans la ligne JSON, filtrée à la requête avec `| json`. Le JSON rend cette séparation facile : on choisit après coup quel champ devient label, alors qu'avec du texte il faudrait le découper en amont.

**Lisibilité.** Pour un humain qui regarde `docker logs` en direct, une ligne texte est plus agréable ; une ligne JSON de Spring en format ECS fait plusieurs centaines de caractères. En pratique on lit les logs dans Grafana, qui affiche les champs JSON proprement, ou avec `jq` / `pino-pretty` en local. On peut aussi garder du texte en développement et du JSON en production (Spring le permet par profil, pino par transport).

**Outillage.** Le texte se lit avec grep, awk et sed, partout, sans rien installer. Le JSON demande jq, un parseur côté agent ou côté Loki, mais c'est le format attendu par tous les outils modernes (Loki, Elasticsearch, Datadog, OpenTelemetry Logs). Il permet aussi la corrélation : le `trace_id` est un champ, Grafana le reconnaît avec un champ dérivé et ouvre directement la trace dans Tempo. Avec du texte, il faudrait une regex de plus, à maintenir.

## Mon choix pour ce projet

JSON structuré pour les trois API, avec une ligne par requête écrite à la fin de la requête (méthode, route, statut, durée, request_id, trace_id), peu de labels Loki et le reste dans la ligne. Le surcoût de stockage mesuré (+2,4 % compressé) est négligeable devant le gain : des requêtes exactes, typées, qui ne cassent pas quand le format évolue, et le lien direct entre logs, métriques et traces. Le texte garde sa place pour des scripts ponctuels ou la lecture en direct pendant le développement.
