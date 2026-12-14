// Exercice 1 : appels repetes de l'endpoint a requete SQL lourde (GROUP BY sur 200 000 lignes)
import http from 'k6/http';
import { check } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://nodejs-backend:3000';
const params = { headers: { Authorization: `Bearer ${__ENV.API_KEY}` } };

export const options = {
  scenarios: {
    heavy: { executor: 'constant-arrival-rate', rate: 2, timeUnit: '1s', duration: __ENV.DURATION || '2m', preAllocatedVUs: 5, maxVUs: 20 },
  },
};

export default function () {
  const res = http.get(`${BASE_URL}/api/stats/sales-by-category?days=365`, params);
  check(res, { 'status 200': (r) => r.status === 200 });
}
