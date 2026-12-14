// Scenario 2 : trafic normal + erreurs 500 volontaires sur les trois API en meme temps.
// 6 req/s normales + 1 req/s en erreur par API = environ 14 % de 5xx (seuil d'alerte : 5 %).
import http from 'k6/http';

const KEY = __ENV.API_KEY;
const DURATION = __ENV.DURATION || '7m';
const APPS = {
  spring: { base: 'http://spring-backend:8080', error: '/api/debug/npe' },
  node: { base: 'http://nodejs-backend:3000', error: '/api/debug/error' },
  laravel: { base: 'http://laravel-backend:8000', error: '/api/debug/error' },
};

function scenario(app, kind, rate) {
  return {
    executor: 'constant-arrival-rate', rate, timeUnit: '1s', duration: DURATION,
    preAllocatedVUs: 5, maxVUs: 30, exec: kind, env: { APP: app },
  };
}

export const options = {
  scenarios: {
    spring_ok: scenario('spring', 'ok', 6),
    spring_err: scenario('spring', 'err', 1),
    node_ok: scenario('node', 'ok', 6),
    node_err: scenario('node', 'err', 1),
    laravel_ok: scenario('laravel', 'ok', 6),
    laravel_err: scenario('laravel', 'err', 1),
  },
};

const params = { headers: { Authorization: `Bearer ${KEY}`, Accept: 'application/json' } };

export function ok() {
  http.get(`${APPS[__ENV.APP].base}/api/products`, params);
}

export function err() {
  http.get(`${APPS[__ENV.APP].base}${APPS[__ENV.APP].error}`, params);
}
