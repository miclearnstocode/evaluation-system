<?php
// Relay /api/* to the Bluehost Gunicorn listener.
$upstream = 'http://127.0.0.1:5250';

$uri = $_SERVER['REQUEST_URI'] ?? '/';
if (!preg_match('#^/api(/|\?|$)#i', $uri)) {
    http_response_code(404);
    exit;
}

$method = $_SERVER['REQUEST_METHOD'];
$body   = file_get_contents('php://input');
$contentType = $_SERVER['CONTENT_TYPE'] ?? $_SERVER['HTTP_CONTENT_TYPE'] ?? '';
$rebuildReport = $method === 'POST'
    && parse_url($uri, PHP_URL_PATH) === '/api/issue-reports'
    && stripos($contentType, 'multipart/form-data') === 0
    && ($body === false || $body === '');

if ($rebuildReport) {
    // PHP may consume the multipart POST before the relay can read its raw body.
    $body = [];
    foreach (['category', 'title', 'description'] as $field) {
        if (isset($_POST[$field]) && is_string($_POST[$field])) {
            $body[$field] = $_POST[$field];
        }
    }
    $image = $_FILES['image'] ?? null;
    if ($image && $image['error'] !== UPLOAD_ERR_NO_FILE) {
        if ($image['error'] !== UPLOAD_ERR_OK || !is_uploaded_file($image['tmp_name'])) {
            $tooLarge = in_array($image['error'], [UPLOAD_ERR_INI_SIZE, UPLOAD_ERR_FORM_SIZE], true);
            http_response_code($tooLarge ? 413 : 400);
            header('Content-Type: application/json');
            echo json_encode(['error' => $tooLarge ? 'The image exceeds the server upload limit.' : 'The image could not be uploaded.']);
            exit;
        }
        $body['image'] = new CURLFile($image['tmp_name'], 'application/octet-stream', 'screenshot');
    }
    if (!$body) {
        http_response_code(400);
        header('Content-Type: application/json');
        echo json_encode(['error' => 'The server could not read the report form. Check the server POST size limit.']);
        exit;
    }
}

// Forward request headers
$headers = [];
foreach ($_SERVER as $k => $v) {
    if (strpos($k, 'HTTP_') === 0) {
        $name = str_replace('_', '-', substr($k, 5));
        if (in_array($name, ['HOST', 'CONNECTION', 'ACCEPT-ENCODING', 'EXPECT', 'CONTENT-LENGTH', 'CONTENT-TYPE'], true)) continue;
        $headers[] = "$name: $v";
    }
}
if (!$rebuildReport && $contentType !== '') {
    $headers[] = 'Content-Type: ' . $contentType;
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
if ($body !== false && $body !== '' && !in_array($method, ['GET', 'HEAD'], true)) {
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
