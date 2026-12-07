<?php
// Relay /api/* to Flask on 127.0.0.1:5200
$upstream = 'http://127.0.0.1:5200';

$uri = $_SERVER['REQUEST_URI'] ?? '/';
if (!preg_match('#^/api(/|\?|$)#i', $uri)) {
    http_response_code(404);
    exit;
}

$method = $_SERVER['REQUEST_METHOD'];
$body   = file_get_contents('php://input');

// Forward request headers
$headers = [];
foreach ($_SERVER as $k => $v) {
    if (strpos($k, 'HTTP_') === 0) {
        $name = str_replace('_', '-', substr($k, 5));
        if (in_array($name, ['HOST', 'CONNECTION', 'ACCEPT-ENCODING', 'EXPECT', 'CONTENT-LENGTH'], true)) continue;
        $headers[] = "$name: $v";
    }
}
if (!empty($_SERVER['CONTENT_TYPE'])) {
    $headers[] = 'Content-Type: ' . $_SERVER['CONTENT_TYPE'];
}
$headers[] = 'Host: ' . ($_SERVER['HTTP_HOST'] ?? 'localhost');
$headers[] = 'X-Forwarded-For: ' . ($_SERVER['REMOTE_ADDR'] ?? '');
$headers[] = 'X-Forwarded-Proto: https';

$respHeaders = [];
$ch = curl_init($upstream . $uri);
curl_setopt_array($ch, [
    CURLOPT_CUSTOMREQUEST  => $method,
    CURLOPT_HTTPHEADER     => $headers,
    CURLOPT_RETURNTRANSFER => true,
    CURLOPT_FOLLOWLOCATION => false,
    CURLOPT_CONNECTTIMEOUT => 5,
    CURLOPT_TIMEOUT        => 120,
    CURLOPT_ENCODING       => '',
    CURLOPT_HEADERFUNCTION => function ($ch, $line) use (&$respHeaders) {
        $respHeaders[] = rtrim($line, "\r\n");
        return strlen($line);
    },
]);
if ($body !== '' && !in_array($method, ['GET', 'HEAD'], true)) {
    curl_setopt($ch, CURLOPT_POSTFIELDS, $body);
}
if ($method === 'HEAD') {
    curl_setopt($ch, CURLOPT_NOBODY, true);
}

$out    = curl_exec($ch);
$status = curl_getinfo($ch, CURLINFO_HTTP_CODE);

if ($out === false || $status === 0) {
    http_response_code(502);
    header('Content-Type: application/json');
    echo json_encode(['error' => 'Upstream unavailable.']);
    exit;
}
curl_close($ch);

http_response_code($status);
$skip = ['transfer-encoding', 'connection', 'content-length', 'content-encoding', 'keep-alive', 'server', 'date'];
foreach ($respHeaders as $h) {
    if (strpos($h, ':') === false) continue; // status line / blank
    [$name, $value] = explode(':', $h, 2);
    if (in_array(strtolower(trim($name)), $skip, true)) continue;
    header(trim($name) . ': ' . trim($value), false); // false keeps multiple Set-Cookie
}
echo $out;
