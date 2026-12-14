// Exercice 1 : cree et remplit la table sales (200 000 lignes par defaut)
// Usage dans le conteneur : node scripts/seed-sales.js [nombre_de_lignes]
require('dotenv').config({ quiet: true });
const { getPool, closePool } = require('../src/db');

const TOTAL = Number(process.argv[2] || 200000);
const BATCH = 5000;
const CATEGORIES = ['informatique', 'audio', 'bureau', 'jeux', 'maison', 'photo', 'reseau', 'stockage'];

// generateur pseudo-aleatoire deterministe : meme jeu de donnees a chaque seed
let seed = 42;
function rand() {
  seed = (seed * 1103515245 + 12345) % 2147483648;
  return seed / 2147483648;
}

async function main() {
  const pool = getPool();
  await pool.query(`CREATE TABLE IF NOT EXISTS sales (
    id INT AUTO_INCREMENT PRIMARY KEY,
    product_id INT NOT NULL,
    category VARCHAR(32) NOT NULL,
    quantity INT NOT NULL,
    unit_price DECIMAL(10,2) NOT NULL,
    sold_at DATETIME NOT NULL
  )`);
  const [[{ n }]] = await pool.query('SELECT COUNT(*) AS n FROM sales');
  if (n >= TOTAL) {
    console.log(`Table sales deja remplie (${n} lignes), rien a faire`);
    return;
  }
  const [products] = await pool.query('SELECT id FROM products');
  const ids = products.map((p) => p.id);
  const now = Date.now();
  const t0 = Date.now();
  for (let done = n; done < TOTAL; done += BATCH) {
    const rows = [];
    for (let i = 0; i < Math.min(BATCH, TOTAL - done); i += 1) {
      rows.push([
        ids[Math.floor(rand() * ids.length)],
        CATEGORIES[Math.floor(rand() * CATEGORIES.length)],
        1 + Math.floor(rand() * 5),
        (5 + rand() * 495).toFixed(2),
        new Date(now - Math.floor(rand() * 730 * 86400000)),
      ]);
    }
    await pool.query('INSERT INTO sales (product_id, category, quantity, unit_price, sold_at) VALUES ?', [rows]);
    process.stdout.write(`\r${Math.min(done + BATCH, TOTAL)} / ${TOTAL}`);
  }
  const [[{ total }]] = await pool.query('SELECT COUNT(*) AS total FROM sales');
  console.log(`\nTable sales : ${total} lignes (${((Date.now() - t0) / 1000).toFixed(1)} s)`);
}

main()
  .catch((err) => {
    console.error('Seed impossible :', err.message);
    process.exitCode = 1;
  })
  .finally(() => closePool());
