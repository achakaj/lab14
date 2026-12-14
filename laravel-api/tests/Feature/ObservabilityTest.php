<?php

namespace Tests\Feature;

use Database\Seeders\ProductSeeder;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\TestCase;

// Lab 14 : /metrics public, labels de route sans id, histogramme SQL, debug desactive
class ObservabilityTest extends TestCase
{
    use RefreshDatabase;

    private array $auth = ['Authorization' => 'Bearer test-key'];

    protected function setUp(): void
    {
        parent::setUp();
        config(['services.api_key' => 'test-key', 'services.metrics_token' => '']);
        $this->seed(ProductSeeder::class);
    }

    public function test_metrics_endpoint_exposes_http_and_sql_metrics(): void
    {
        $this->getJson('/api/products/1', $this->auth)->assertOk();
        $this->getJson('/api/products/2', $this->auth)->assertOk();

        $response = $this->get('/metrics')->assertOk();
        $this->assertStringStartsWith('text/plain', $response->headers->get('Content-Type'));
        $body = $response->getContent();
        $this->assertStringContainsString('laravel_http_requests_total{method="GET",route="/api/products/{product}",status="200"} 2', $body);
        $this->assertStringContainsString('laravel_http_request_duration_seconds_bucket', $body);
        $this->assertStringContainsString('laravel_sql_query_duration_seconds_bucket{operation="select"', $body);
        // jamais l'URL brute dans le label route
        $this->assertStringNotContainsString('route="/api/products/1"', $body);
    }

    public function test_metrics_token_is_required_when_configured(): void
    {
        config(['services.metrics_token' => 'jeton-test']);
        $this->get('/metrics')->assertStatus(401);
        $this->get('/metrics', ['Authorization' => 'Bearer jeton-test'])->assertOk();
    }

    public function test_debug_endpoint_is_disabled_by_default(): void
    {
        $this->getJson('/api/debug/error', $this->auth)->assertNotFound();
    }

    public function test_api_health_is_public(): void
    {
        $this->getJson('/api/health')->assertOk()->assertExactJson(['status' => 'UP']);
    }
}
