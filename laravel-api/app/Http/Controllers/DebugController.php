<?php

namespace App\Http\Controllers;

use RuntimeException;

// Lab 14, scenario "erreur 500". Route enregistree seulement si ENABLE_DEBUG_ENDPOINTS=true
// (voir routes/api.php). Ne jamais activer en production.
class DebugController
{
    public function error(): never
    {
        throw new RuntimeException('Erreur volontaire (endpoint de debug)');
    }
}
