// Metriques Prometheus de l'API Express (prom-client)
const crypto = require('crypto');
const client = require('prom-client');

const register = new client.Registry();
register.setDefaultLabels({ application: 'nodejs-backend-api' });

// metriques par defaut : CPU, memoire, heap, event loop lag...
// (l'option timeout du lab n'existe plus dans prom-client 15)
client.collectDefaultMetrics({ register });

// compteur demande par le lab
const httpRequests = new client.Counter({
  name: 'nodejs_http_requests_total',
  help: 'Nombre de requetes HTTP traitees',
  labelNames: ['method', 'route', 'status'],
  registers: [register],
});

// histogramme ajoute pour pouvoir calculer latence moyenne et p95
const httpDuration = new client.Histogram({
  name: 'nodejs_http_request_duration_seconds',
  help: 'Duree des requetes HTTP en secondes',
  labelNames: ['method', 'route', 'status'],
  buckets: [0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10],
  registers: [register],
});

// exercice 1 : duree des requetes SQL, label query a faible cardinalite
const sqlDuration = new client.Histogram({
  name: 'nodejs_sql_query_duration_seconds',
  help: 'Duree des requetes SQL en secondes',
  labelNames: ['query'],
  // jusqu'a 30 s : la requete de l'exercice 1 prend plusieurs secondes sous charge
  buckets: [0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30],
  registers: [register],
});

// route = motif Express (/api/products/:id) et jamais l'URL brute,
// sinon une serie par id et explosion de la cardinalite
function routeLabel(req) {
  if (req.route && req.route.path) {
    const base = (req.res && req.res.locals.baseUrl) || req.baseUrl || '';
    const route = `${base}${req.route.path}`;
    // "/api/products/" (route "/" d'un routeur monte) devient "/api/products"
    return route.length > 1 && route.endsWith('/') ? route.slice(0, -1) : route;
  }
  return 'unmatched';
}

function metricsMiddleware(req, res, next) {
  if (req.path === '/metrics') return next();
  const end = httpDuration.startTimer();
  res.on('finish', () => {
    const labels = { method: req.method, route: routeLabel(req), status: String(res.statusCode) };
    httpRequests.inc(labels);
    end(labels);
  });
  return next();
}

// mesure une requete SQL : await timeSql('find_all', () => pool.query(...))
async function timeSql(query, fn) {
  const end = sqlDuration.startTimer({ query });
  try {
    return await fn();
  } finally {
    end();
  }
}

// METRICS_TOKEN optionnel : si defini, Bearer obligatoire (comparaison en temps constant)
function tokenOk(req, expected) {
  if (!expected) return true;
  const header = req.get('Authorization') || '';
  const provided = Buffer.from(header.startsWith('Bearer ') ? header.slice(7) : '', 'utf8');
  const exp = Buffer.from(expected, 'utf8');
  return provided.length === exp.length && crypto.timingSafeEqual(provided, exp);
}

function metricsHandler(getToken = () => process.env.METRICS_TOKEN || '') {
  return async (req, res) => {
    if (!tokenOk(req, getToken())) {
      return res.status(401).json({ status: 401, message: 'Unauthorized' });
    }
    res.set('Content-Type', register.contentType);
    return res.end(await register.metrics());
  };
}

module.exports = { register, metricsMiddleware, metricsHandler, timeSql, routeLabel };
