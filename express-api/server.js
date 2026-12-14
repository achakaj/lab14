// Point d'entree : charge .env, prepare la table puis ecoute
// (en Docker : node --require ./tracing.js server.js, voir Dockerfile)
require('dotenv').config({ quiet: true });
const { createApp } = require('./app');
const { logger } = require('./src/observability/logger');

const PORT = Number(process.env.PORT || 3000);

async function start() {
  const app = createApp();
  // la base peut mettre quelques secondes a etre prete (Docker)
  for (let attempt = 1; ; attempt += 1) {
    try {
      await app.locals.repo.init();
      break;
    } catch (err) {
      if (attempt >= 30) throw err;
      logger.warn({ msg: `Base non disponible (${err.code || err.message}), nouvel essai ${attempt}/30` });
      await new Promise((r) => setTimeout(r, 2000));
    }
  }
  if (!process.env.API_KEY) {
    logger.warn({ msg: 'API_KEY non definie : toutes les routes /api protegees renverront 401' });
  }
  if (process.env.ENABLE_DEBUG_ENDPOINTS === 'true') {
    logger.warn({ msg: 'Endpoints de debug actives (/api/debug/*) : a ne jamais faire en production' });
  }
  app.listen(PORT, () => logger.info({ msg: `product-api-express sur le port ${PORT}` }));
}

start().catch((err) => {
  logger.fatal({ msg: 'Demarrage impossible', error: err.message });
  process.exit(1);
});
