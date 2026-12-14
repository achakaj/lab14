// Traces OpenTelemetry : charge AVANT l'application (node --require ./tracing.js server.js)
// pour que les modules http, express et mysql2 soient instrumentes.
// Desactive si OTEL_EXPORTER_OTLP_ENDPOINT n'est pas defini (tests, lancement local).
const endpoint = process.env.OTEL_EXPORTER_OTLP_ENDPOINT;

if (endpoint && process.env.OTEL_SDK_DISABLED !== 'true') {
  const { NodeSDK } = require('@opentelemetry/sdk-node');
  const { getNodeAutoInstrumentations } = require('@opentelemetry/auto-instrumentations-node');
  const { OTLPTraceExporter } = require('@opentelemetry/exporter-trace-otlp-grpc');

  const sdk = new NodeSDK({
    // OTEL_SERVICE_NAME est lu dans l'environnement (nodejs-backend)
    traceExporter: new OTLPTraceExporter({ url: endpoint }),
    instrumentations: [
      getNodeAutoInstrumentations({
        // fs et dns generent beaucoup de spans sans interet ici
        '@opentelemetry/instrumentation-fs': { enabled: false },
        '@opentelemetry/instrumentation-dns': { enabled: false },
        '@opentelemetry/instrumentation-net': { enabled: false },
        // pas de trace pour le scrape Prometheus ni le healthcheck
        '@opentelemetry/instrumentation-http': {
          ignoreIncomingRequestHook: (req) => req.url === '/metrics' || req.url === '/health',
        },
      }),
    ],
  });
  sdk.start();

  process.on('SIGTERM', () => {
    sdk.shutdown().finally(() => process.exit(0));
  });
}
