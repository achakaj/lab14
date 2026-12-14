<?php

namespace App\Logging;

use Monolog\Formatter\JsonFormatter;
use Monolog\LogRecord;
use Throwable;

// Lab 14 : une ligne JSON "a plat" par evenement (les champs du contexte au premier niveau),
// pour que LogQL puisse filtrer directement avec | json | status="500".
class JsonLineFormatter extends JsonFormatter
{
    public function format(LogRecord $record): string
    {
        $data = [
            '@timestamp' => $record->datetime->format('Y-m-d\TH:i:s.vP'),
            'level' => strtolower($record->level->getName()),
            'service' => 'laravel-backend',
            'message' => $record->message,
        ];
        foreach ($record->context as $key => $value) {
            if ($value instanceof Throwable) {
                // classe, message et emplacement, sans la pile complete
                $data['exception'] = $value::class;
                $data['error'] = $value->getMessage();
                $data['error_location'] = basename($value->getFile()).':'.$value->getLine();

                continue;
            }
            $data[$key] = $value;
        }

        return $this->toJson($this->normalize($data), true)."\n";
    }
}
