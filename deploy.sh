#!/bin/bash

KEEP_FILES=(".htaccess" "api-relay.php" "out.zip")

# 1. Navigate to the web root
cd ~/public_html || { echo "Failed to find public_html"; exit 1; }

# 2. Check if the zip file exists
if [ ! -f "out.zip" ]; then
  echo "❌ Error: out.zip not found in public_html."
  echo "Please upload your new out.zip via cPanel File Manager first."
  exit 1
fi

# 3. Safety net: backup the protected files
BACKUP_DIR=$(mktemp -d)
cp -a .htaccess api-relay.php "$BACKUP_DIR"/ 2>/dev/null

echo "🧹 Cleaning up old files (keeping .htaccess, api-relay.php, out.zip)..."
find . -mindepth 1 -maxdepth 1 \
  ! -name '.htaccess' \
  ! -name 'api-relay.php' \
  ! -name 'out.zip' \
  -exec rm -rf {} +

echo "📦 Extracting new build..."
unzip -q -o out.zip

# 4. Handle the nested 'out' folder trap
if [ -d "out" ]; then
  echo "📂 Moving files out of the nested 'out' folder..."
  # Overwrites: a newer .htaccess / api-relay.php from the zip wins
  cp -a out/. .
  rm -rf out
fi

# 5. Restore protected files if the zip didn't include them
for f in .htaccess api-relay.php; do
  if [ ! -f "$f" ] && [ -f "$BACKUP_DIR/$f" ]; then
    echo "♻️  Restoring $f from backup (not in zip)"
    cp -a "$BACKUP_DIR/$f" .
  fi
done
rm -rf "$BACKUP_DIR"

# Keep production requests on HTTPS before any other rewrite rule.
if [ -f ".htaccess" ] && ! grep -Fq "# BEGIN evaluation-system HTTPS" .htaccess; then
  TEMP_HTACCESS=$(mktemp .htaccess.XXXXXX)
  cat > "$TEMP_HTACCESS" <<'EOF'
# BEGIN evaluation-system HTTPS
<IfModule mod_rewrite.c>
  RewriteEngine On
  RewriteCond %{HTTPS} !=on
  RewriteCond %{HTTP_HOST} ^(evaluation|gsu)\.capsu\.edu\.ph$ [NC]
  RewriteRule ^ https://%{HTTP_HOST}%{REQUEST_URI} [R=308,L,NE]
</IfModule>
# END evaluation-system HTTPS
EOF
  cat .htaccess >> "$TEMP_HTACCESS"
  mv "$TEMP_HTACCESS" .htaccess
  echo "🔒 Added HTTPS-only redirects for production hosts"
fi

if [ -f ".htaccess" ] && ! grep -Fq "# BEGIN evaluation-system performance" .htaccess; then
  cat >> .htaccess <<'EOF'

# BEGIN evaluation-system performance
<IfModule mod_deflate.c>
  AddOutputFilterByType DEFLATE text/html text/plain text/css text/javascript application/javascript application/json application/manifest+json image/svg+xml
</IfModule>
<IfModule mod_expires.c>
  ExpiresActive On
  <FilesMatch "\.(?:js|css|woff2)$">
    ExpiresDefault "access plus 1 year"
  </FilesMatch>
  <FilesMatch "\.(?:webp|png|jpg|jpeg|svg|ico)$">
    ExpiresDefault "access plus 1 day"
  </FilesMatch>
</IfModule>
<IfModule mod_headers.c>
  <FilesMatch "\.(?:js|css|woff2)$">
    Header set Cache-Control "public, max-age=31536000, immutable"
  </FilesMatch>
  <FilesMatch "\.(?:webp|png|jpg|jpeg|svg|ico)$">
    Header set Cache-Control "public, max-age=86400"
  </FilesMatch>
</IfModule>
# END evaluation-system performance
EOF
  echo "⚡ Added guarded compression and static asset caching rules to .htaccess"
fi

if [ -f ".htaccess" ] && ! grep -Fq "# BEGIN evaluation-system HSTS" .htaccess; then
  cat >> .htaccess <<'EOF'

# BEGIN evaluation-system HSTS
<IfModule mod_headers.c>
  Header always set Strict-Transport-Security "max-age=31536000; includeSubDomains" env=HTTPS
</IfModule>
# END evaluation-system HSTS
EOF
  echo "🔐 Added HSTS for HTTPS responses"
fi

echo "🧹 Removing the zip file..."
rm -f out.zip

echo "🔒 Setting correct permissions..."
find . -type d -exec chmod 755 {} \;
find . -type f -exec chmod 644 {} \;

# 6. Verify the critical files
for f in .htaccess api-relay.php; do
  [ -f "$f" ] && echo "✔ $f present" || echo "⚠️  $f MISSING, /api will break"
done

echo "✅ Deployment complete!"
echo "Check: curl -i https://evaluation.capsu.edu.ph/api/auth/me   (expect 401 JSON)"