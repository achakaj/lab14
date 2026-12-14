// Scenario 1 : charge constante de 100 requetes/s pendant 3 minutes sur l'API Node.js
// Lance par scripts/01-load-test.sh (image grafana/k6, reseau Docker du lab)
import http from 'k6/http';
import { check } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://nodejs-backend:3000';
const params = { headers: { Authorization: `Bearer ${__ENV.API_KEY}` }, tags: { name: 'GET /api/products' } };

export const options = {
  scenarios: {
    constant_100_rps: {
      executor: 'constant-arrival-rate',
      rate: Number(__ENV.RATE || 100),
      timeUnit: '1s',
      duration: __ENV.DURATION || '3m',
      preAllocatedVUs: 50,
      maxVUs: 200,
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<500'],
  },
};

export default function () {
  const res = http.get(`${BASE_URL}/api/products`, params);
  check(res, { 'status 200': (r) => r.status === 200 });
}
