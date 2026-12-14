// Application Express sans listen(), importable par Supertest
const fs = require('fs');
const path = require('path');
const express = require('express');
const yaml = require('js-yaml');
const swaggerUi = require('swagger-ui-express');
const { productRouter } = require('./src/routes/products');
const { statsRouter } = require('./src/routes/stats');
const { debugRouter } = require('./src/routes/debug');
const { apiKeyAuth } = require('./src/middleware/apiKey');
const { mysqlRepository } = require('./src/productRepository');
const { metricsMiddleware, metricsHandler } = require('./src/observability/metrics');
const { logger, requestLogger } = require('./src/observability/logger');

// une seule source de verite pour la doc : openapi.yaml
const spec = yaml.load(fs.readFileSync(path.join(__dirname, 'openapi.yaml'), 'utf8'));

// memorise le prefixe de montage (/api/products...) : Express le remet a vide quand
// une erreur sort du routeur, et le label route deviendrait "/error" au lieu de "/api/debug/error"
function keepBaseUrl(req, res, next) {
  res.locals.baseUrl = req.baseUrl;
  next();
}

function createApp({
  repo = mysqlRepository(),
  apiKey,
  metricsToken,
  debugEndpoints = process.env.ENABLE_DEBUG_ENDPOINTS === 'true',
} = {}) {
  const app = express();
  app.disable('x-powered-by');

  // lab 14 : metriques et logs de chaque requete (enregistres sur 'finish')
  app.use(metricsMiddleware);
  app.use(requestLogger);
  app.use(express.json());

  // routes publiques (hors cle API) : sante et metriques
  app.get('/health', (req, res) => res.json({ status: 'UP' }));
  app.get('/api/health', (req, res) => res.json({ status: 'UP' }));
  const getToken = metricsToken !== undefined ? () => metricsToken : undefined;
  app.get('/metrics', metricsHandler(getToken));
  app.get('/api-docs.json', (req, res) => res.json(spec));
  app.use('/api-docs', swaggerUi.serve, swaggerUi.setup(spec));

  // tout le reste de /api/** est protege par la cle API
  const getKey = apiKey !== undefined ? () => apiKey : undefined;
  app.use('/api', apiKeyAuth(getKey));
  app.use('/api/products', keepBaseUrl, productRouter(repo));
  app.use('/api/stats', keepBaseUrl, statsRouter());
  if (debugEndpoints) {
    app.use('/api/debug', keepBaseUrl, debugRouter());
  }

  app.use('/api', (req, res) => res.status(404).json({ status: 404, message: 'Not found' }));

  // JSON mal forme -> 400, le reste -> 500 sans details internes
  // eslint-disable-next-line no-unused-vars
  app.use((err, req, res, next) => {
    if (err.type === 'entity.parse.failed') {
      return res.status(400).json({ status: 400, message: 'Malformed JSON body' });
    }
    logger.error({ msg: 'unhandled_error', error: err.message, path: req.originalUrl.split('?')[0] });
    return res.status(500).json({ status: 500, message: 'Internal server error' });
  });

  app.locals.repo = repo;
  return app;
}

module.exports = { createApp, spec };
