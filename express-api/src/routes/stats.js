// Exercice 1 : endpoint appuye sur une requete SQL lourde (agregation sur la table sales)
// La table est remplie par scripts/seed-sales.js (200 000 lignes par defaut).
const express = require('express');
const { getPool } = require('../db');
const { timeSql } = require('../observability/metrics');

// GROUP BY sur toute la table, jointure avec products, sans index sur category :
// MySQL doit parcourir toutes les lignes, c'est volontaire pour l'exercice
const SALES_BY_CATEGORY = `
  SELECT s.category,
         COUNT(*)                          AS orders,
         SUM(s.quantity)                   AS units,
         ROUND(SUM(s.quantity * s.unit_price), 2) AS revenue,
         ROUND(AVG(s.quantity * s.unit_price), 2) AS avg_order,
         COUNT(DISTINCT s.product_id)      AS products,
         MAX(p.name)                       AS sample_product
  FROM sales s
  LEFT JOIN products p ON p.id = s.product_id
  WHERE s.sold_at >= ?
  GROUP BY s.category
  ORDER BY revenue DESC`;

function statsRouter() {
  const router = express.Router();

  router.get('/sales-by-category', async (req, res) => {
    const days = Math.min(Math.max(Number(req.query.days) || 365, 1), 3650);
    const since = new Date(Date.now() - days * 86400000);
    try {
      const [rows] = await timeSql('sales_by_category', () => getPool().query(SALES_BY_CATEGORY, [since]));
      res.json({ days, categories: rows });
    } catch (err) {
      if (err.code === 'ER_NO_SUCH_TABLE') {
        return res.status(503).json({ status: 503, message: 'Table sales absente : lancer scripts/seed-sales.js' });
      }
      throw err;
    }
    return undefined;
  });

  return router;
}

module.exports = { statsRouter };
