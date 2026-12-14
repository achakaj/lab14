// Exercice 1 : appels de l'endpoint a requete SQL lourde (GROUP BY + jointure sur 200 000 lignes).
// Un seul utilisateur virtuel qui enchaine les appels : on mesure la requete elle-meme,
// sans file d'attente (a 2 appels/s MySQL, limite a 1 CPU, n'arrivait plus a suivre).
import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://nodejs-backend:3000';
const params = { headers: { Authorization: `Bearer ${__ENV.API_KEY}` }, timeout: '60s' };

export const options = {
  scenarios: {
    heavy: { executor: 'constant-vus', vus: Number(__ENV.VUS || 1), duration: __ENV.DURATION || '2m' },
  },
};

export default function () {
  const res = http.get(`${BASE_URL}/api/stats/sales-by-category?days=365`, params);
  check(res, { 'status 200': (r) => r.status === 200 });
  sleep(1);
}
