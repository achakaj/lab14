<?php

use App\Http\Controllers\DebugController;
use App\Http\Controllers\ProductController;
use Illuminate\Support\Facades\Route;

// toutes les routes /api/** demandent la cle API
Route::middleware('api.key')->group(function () {
    // exercice 1
    Route::patch('products/{product}/price', [ProductController::class, 'updatePrice']);
    Route::apiResource('products', ProductController::class);

    // lab 14 : erreur 500 volontaire, seulement si ENABLE_DEBUG_ENDPOINTS=true (jamais en production)
    if (config('services.debug_endpoints')) {
        Route::get('debug/error', [DebugController::class, 'error']);
    }
});
