// Logs JSON structures avec pino : une ligne par requete, ecrite a la FIN
// (le lab loggait au debut de la requete, donc sans le statut)
const crypto = require('crypto');
const pino = require('pino');
const { trace } = require('@opentelemetry/api');
const { routeLabel } = require('./metrics');

const logger = pino({
  level: process.env.LOG_LEVEL || 'info',
  base: { service: 'nodejs-backend' },
  timestamp: pino.stdTimeFunctions.isoTime,
  // niveau en texte ("info", "error") plutot qu'en nombre, plus simple en LogQL
  formatters: { level: (label) => ({ level: label }) },
  // ne jamais ecrire de secret dans les logs
  redact: ['req.headers.authorization', 'headers.authorization'],
});

// trace_id du span actif (OpenTelemetry), pour sauter du log a la trace dans Grafana
function currentTraceId() {
  const span = trace.getActiveSpan();
  if (!span) return undefined;
  const ctx = span.spanContext();
  return ctx && ctx.traceId !== '00000000000000000000000000000000' ? ctx.traceId : undefined;
}

// Choix : l'adresse IP n'est PAS journalisee (donnee personnelle au sens du RGPD,
// inutile pour le diagnostic dans ce lab). Pas de corps de requete non plus.
function requestLogger(req, res, next) {
  if (req.path === '/metrics' || req.path === '/health') return next();
  const start = process.hrtime.bigint();
  const requestId = req.get('X-Request-Id') || crypto.randomUUID();
  res.set('X-Request-Id', requestId);
  // le span HTTP est actif ici ; sur 'finish' le contexte peut etre perdu
  const traceId = currentTraceId();
  res.on('finish', () => {
    const durationMs = Number(process.hrtime.bigint() - start) / 1e6;
    const entry = {
      msg: 'request',
      method: req.method,
      route: routeLabel(req),
      path: req.originalUrl.split('?')[0],
      status: res.statusCode,
      duration_ms: Math.round(durationMs * 100) / 100,
      request_id: requestId,
      trace_id: traceId,
    };
    if (res.statusCode >= 500) logger.error(entry);
    else if (res.statusCode >= 400) logger.warn(entry);
    else logger.info(entry);
  });
  return next();
}

module.exports = { logger, requestLogger, currentTraceId };
