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