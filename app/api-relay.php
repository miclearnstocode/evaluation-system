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
$path = rtrim(parse_url($uri, PHP_URL_PATH) ?? '', '/');
$isGoogleRedirect = $path === '/api/auth/google/redirect';
$multipartRoutes = [
    '/api/issue-reports' => [['category', 'title', 'description'], ['image']],
    '/api/admin/announcements' => [['title', 'body', 'category', 'status', 'announcement_date'], ['qr', 'attachments']],
];
$rebuildMultipart = $method === 'POST'
    && isset($multipartRoutes[$path])
    && stripos($contentType, 'multipart/form-data') === 0
    && ($body === false || $body === '');

function relay_form_error($status, $message) {
    http_response_code($status);
    header('Content-Type: application/json');
    echo json_encode(['error' => $message]);
    exit;
}

function relay_upload($error, $temporary, $name) {
    if ($error === UPLOAD_ERR_NO_FILE) return null;
    if (in_array($error, [UPLOAD_ERR_INI_SIZE, UPLOAD_ERR_FORM_SIZE], true)) {
        relay_form_error(413, 'An attachment exceeds the server upload limit.');
    }
    if ($error !== UPLOAD_ERR_OK || !is_uploaded_file($temporary)) {
        relay_form_error(400, 'An attachment could not be uploaded.');
    }
    return new CURLFile($temporary, 'application/octet-stream', $name);
}

if ($rebuildMultipart) {
    // PHP can parse multipart POST into superglobals before php://input is read.
    [$fields, $uploadFields] = $multipartRoutes[$path];
    if (!$_POST && !$_FILES) {
        relay_form_error(400, 'The server could not read the upload form. Check the server POST size limit.');
    }
    $body = [];
    foreach ($fields as $field) {
        if (isset($_POST[$field]) && is_string($_POST[$field])) {
            $body[$field] = $_POST[$field];
        }
    }
    foreach ($uploadFields as $field) {
        $upload = $_FILES[$field] ?? null;
        if (!$upload) continue;
        if (is_array($upload['error'])) {
            if ($field !== 'attachments') relay_form_error(400, 'Invalid upload field.');
            foreach ($upload['error'] as $index => $error) {
                if (!is_int($error)) relay_form_error(400, 'Invalid attachment.');
                $file = relay_upload($error, $upload['tmp_name'][$index], $upload['name'][$index]);
                if ($file !== null) $body[$field . '[' . count($body) . ']'] = $file;
            }
        } else {
            $file = relay_upload($upload['error'], $upload['tmp_name'], $upload['name']);
            if ($file !== null) $body[$field] = $file;
        }
    }
    if (!$body) relay_form_error(400, 'The server could not read the upload form.');
}

// Forward request headers
$headers = [];
foreach ($_SERVER as $k => $v) {
    if (strpos($k, 'HTTP_') === 0) {
        $name = str_replace('_', '-', substr($k, 5));
        if ($isGoogleRedirect && $name === 'ORIGIN') continue;
        if (in_array($name, ['HOST', 'CONNECTION', 'ACCEPT-ENCODING', 'EXPECT', 'CONTENT-LENGTH', 'CONTENT-TYPE'], true)) continue;
        $headers[] = "$name: $v";
    }
}
if (!$rebuildMultipart && $contentType !== '') {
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
