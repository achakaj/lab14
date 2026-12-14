// Tests Mocha + Supertest : depot en memoire, jamais la base de dev
// pas de logs JSON pendant les tests
process.env.LOG_LEVEL = 'silent';
const assert = require('assert');
const request = require('supertest');
const { createApp } = require('../app');
const { memoryRepository } = require('../src/productRepository');

const KEY = 'test-key';
const auth = { Authorization: `Bearer ${KEY}` };

describe('Product API Express', () => {
  let app;

  // donnees recreees avant chaque test
  beforeEach(() => {
    app = createApp({
      apiKey: KEY,
      repo: memoryRepository([
        { name: 'Clavier', price: 49.9 },
        { name: 'Souris', price: 19.9 },
      ]),
    });
  });

  it('GET /health est public', async () => {
    const res = await request(app).get('/health').expect(200);
    assert.deepStrictEqual(res.body, { status: 'UP' });
  });

  it('GET /api/products renvoie un tableau simple', async () => {
    const res = await request(app).get('/api/products').set(auth).expect(200);
    assert.ok(Array.isArray(res.body));
    assert.strictEqual(res.body.length, 2);
    assert.deepStrictEqual(Object.keys(res.body[0]).sort(), ['id', 'name', 'price']);
  });

  it('POST /api/products cree un produit (201)', async () => {
    const res = await request(app).post('/api/products').set(auth)
      .send({ name: 'Clavier mécanique', price: 79.99 }).expect(201);
    assert.ok(res.body.id);
    assert.strictEqual(res.body.name, 'Clavier mécanique');
    assert.strictEqual(res.body.price, 79.99);
  });

  it('POST invalide renvoie 400 avec message et erreurs', async () => {
    const res = await request(app).post('/api/products').set(auth)
      .send({ name: '  ', price: -1 }).expect(400);
    assert.strictEqual(res.body.message, 'Validation failed');
    assert.ok(res.body.errors.name);
    assert.ok(res.body.errors.price);
  });

  it('JSON mal forme renvoie 400', async () => {
    await request(app).post('/api/products').set(auth)
      .set('Content-Type', 'application/json').send('{"name":').expect(400);
  });

  it('GET id inconnu renvoie 404 JSON', async () => {
    const res = await request(app).get('/api/products/999').set(auth).expect(404);
    assert.ok(res.body.message);
  });

  it('PUT puis PATCH price', async () => {
    let res = await request(app).put('/api/products/1').set(auth)
      .send({ name: 'Clavier RGB', price: 59.9 }).expect(200);
    assert.strictEqual(res.body.name, 'Clavier RGB');
    res = await request(app).patch('/api/products/1/price').set(auth)
      .send({ price: 39.5 }).expect(200);
    assert.strictEqual(res.body.price, 39.5);
    await request(app).patch('/api/products/1/price').set(auth).send({}).expect(400);
  });

  it('DELETE renvoie 204 puis 404', async () => {
    await request(app).delete('/api/products/1').set(auth).expect(204);
    await request(app).get('/api/products/1').set(auth).expect(404);
  });

  it('cle absente ou fausse renvoie 401', async () => {
    await request(app).get('/api/products').expect(401);
    const res = await request(app).get('/api/products')
      .set('Authorization', 'Bearer mauvaise-cle').expect(401);
    assert.strictEqual(res.body.status, 401);
  });

  it('la spec OpenAPI est servie et sa version est une chaine', async () => {
    const res = await request(app).get('/api-docs.json').expect(200);
    assert.strictEqual(res.body.info.version, '1.0');
    await request(app).get('/api-docs/').expect(200);
  });

  // lab 14 : instrumentation
  it('GET /metrics expose les metriques au format Prometheus', async () => {
    await request(app).get('/api/products/1').set(auth).expect(200);
    await request(app).get('/api/products/2').set(auth).expect(200);
    const res = await request(app).get('/metrics').expect(200);
    assert.match(res.headers['content-type'], /text\/plain/);
    assert.match(res.text, /nodejs_http_requests_total\{.*route="\/api\/products\/:id".*\}/);
    assert.match(res.text, /nodejs_http_request_duration_seconds_bucket/);
    assert.match(res.text, /nodejs_eventloop_lag_seconds/);
    // jamais l'URL brute avec l'id dans le label route
    assert.doesNotMatch(res.text, /route="\/api\/products\/1"/);
  });

  it('les endpoints de debug sont absents par defaut', async () => {
    await request(app).get('/api/debug/error').set(auth).expect(404);
  });

  it('endpoint de debug actif seulement si demande : 500 JSON', async () => {
    const dbg = createApp({ apiKey: KEY, repo: memoryRepository([]), debugEndpoints: true });
    const res = await request(dbg).get('/api/debug/error').set(auth).expect(500);
    assert.strictEqual(res.body.status, 500);
    // le label route garde le prefixe meme quand l'erreur remonte du routeur
    const metrics = await request(dbg).get('/metrics').expect(200);
    assert.match(metrics.text, /route="\/api\/debug\/error",status="500"/);
  });

  it('METRICS_TOKEN : /metrics exige le Bearer si un jeton est configure', async () => {
    const secured = createApp({ apiKey: KEY, metricsToken: 'jeton-test', repo: memoryRepository([]) });
    await request(secured).get('/metrics').expect(401);
    await request(secured).get('/metrics').set('Authorization', 'Bearer jeton-test').expect(200);
  });

  it('/api/health est public', async () => {
    await request(app).get('/api/health').expect(200);
  });
});
