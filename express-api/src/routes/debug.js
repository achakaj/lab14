// Endpoints de debug pour les scenarios de validation du lab 14.
// Montes UNIQUEMENT si ENABLE_DEBUG_ENDPOINTS=true. Ne jamais l'activer en production :
// ils provoquent volontairement des erreurs 500 et une consommation de memoire.
const express = require('express');

// memoire retenue volontairement (scenario de l'alerte memoire 85 %)
const retained = [];

function debugRouter() {
  const router = express.Router();

  // erreur 500 reelle, passee au gestionnaire d'erreurs global
  router.get('/error', () => {
    throw new Error('Erreur volontaire (endpoint de debug)');
  });

  // alloue N Mo hors heap V8 (Buffer) : visible dans la memoire du conteneur
  router.post('/memory', (req, res) => {
    const mb = Math.min(Math.max(Number(req.query.mb) || 50, 1), 1024);
    for (let i = 0; i < mb; i += 1) {
      // fill() touche chaque page : la memoire est vraiment utilisee (RSS)
      retained.push(Buffer.alloc(1024 * 1024, 1));
    }
    res.json({ allocated_mb: mb, retained_mb: retained.length });
  });

  router.delete('/memory', (req, res) => {
    const released = retained.length;
    retained.length = 0;
    res.json({ released_mb: released });
  });

  return router;
}

module.exports = { debugRouter };
