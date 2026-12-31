#!/usr/bin/env bash
# Build the dashboard and run it on the server. Usage: ./deploy.sh
# Settings come from deploy.env (not committed): HOST is required; SSH_USER, PORT, API_HOST are optional.
# SSH asks for the password if no key is installed. Never store the password in these files.
set -euo pipefail
cd "$(dirname "$0")"

[ -f deploy.env ] && . ./deploy.env
HOST="${HOST:?Set HOST=<server ip> in deploy.env}"
SSH_USER="${SSH_USER:-root}"
PORT="${PORT:-4000}"
API_HOST="${API_HOST:-api.dawavillage.com}"
NAME=dawa-dashboard
APP_DIR="/opt/$NAME"

# Share one connection so the password is only asked for once.
SSH_OPTS=(-o ConnectTimeout=15 -o StrictHostKeyChecking=accept-new
  -o ControlMaster=auto -o ControlPersist=120 -o "ControlPath=$HOME/.ssh/cm-%C")
remote() { ssh "${SSH_OPTS[@]}" "$SSH_USER@$HOST" "$1"; }
WORK="$(mktemp -d)"
cleanup() {
  ssh "${SSH_OPTS[@]}" -O exit "$SSH_USER@$HOST" >/dev/null 2>&1 || true
  rm -rf "$WORK"
}
trap cleanup EXIT

echo "==> Checking $HOST"
remote "
  set -e
  if ! command -v docker >/dev/null && ! command -v nginx >/dev/null; then
    echo 'Neither Docker nor nginx is installed on the server. Install one, then run this again.'; exit 1
  fi
  if ss -ltn | awk '{print \$4}' | grep -q ':$PORT\$' && [ ! -d $APP_DIR/dist ]; then
    echo 'Port $PORT is already used by another app. Set a different PORT in deploy.env.'; exit 1
  fi
"

echo "==> Building"
(cd frontend && npm ci --no-audit --no-fund --loglevel=error && npm run build)
cp -R frontend/dist "$WORK/dist.new"

command cat > "$WORK/nginx.conf.new" <<NGINX
server {
    listen $PORT;
    server_name _;
    root $APP_DIR/dist;
    client_max_body_size 25M;

    # Look the API up at request time, because its IP addresses can change.
    resolver 1.1.1.1 8.8.8.8 valid=300s ipv6=off;
    set \$api $API_HOST;

    location ~ ^/(api|media|privacy|terms)(/|\$) {
        proxy_pass https://\$api\$request_uri;
        proxy_ssl_server_name on;
        proxy_set_header Host \$api;
        proxy_read_timeout 60s;
    }

    location /assets/ {
        try_files \$uri =404;
        add_header Cache-Control "public, max-age=31536000, immutable";
    }

    location / {
        try_files \$uri /index.html;
        add_header Cache-Control "no-cache";
    }
}
NGINX

echo "==> Uploading"
COPYFILE_DISABLE=1 tar --no-xattrs -C "$WORK" -czf - dist.new nginx.conf.new |
  remote "mkdir -p $APP_DIR && rm -rf $APP_DIR/dist.new && tar -C $APP_DIR -xzf -"

echo "==> Starting on port $PORT"
remote "
  set -e
  cd $APP_DIR
  # Stay on the web server used by the first deploy, even if Docker is installed later.
  if [ -e /etc/nginx/conf.d/$NAME.conf ] || ! command -v docker >/dev/null; then MODE=nginx; else MODE=docker; fi
  # HTTPS settings may have been added to the config on the server (certbot does this).
  # Keep that file and only update the API address in it.
  if [ -f nginx.conf ] && grep -q ssl_certificate nginx.conf; then
    sed 's/set \\\$api .*;/set \\\$api $API_HOST;/' nginx.conf > nginx.conf.new
  fi
  if [ \$MODE = docker ]; then
    docker pull -q nginx:1.27-alpine >/dev/null
    docker run --rm -e NGINX_ENTRYPOINT_QUIET_LOGS=1 -v $APP_DIR/nginx.conf.new:/etc/nginx/conf.d/default.conf:ro nginx:1.27-alpine nginx -t -q
  fi
  rm -rf dist.prev
  [ ! -d dist ] || mv dist dist.prev
  mv dist.new dist
  chmod -R a+rX dist
  [ ! -f nginx.conf ] || cp nginx.conf nginx.conf.prev
  mv nginx.conf.new nginx.conf
  if [ \$MODE = docker ]; then
    docker rm -f $NAME >/dev/null 2>&1 || true
    docker run -d --name $NAME --restart unless-stopped -p $PORT:$PORT \
      -v $APP_DIR:$APP_DIR:ro -v $APP_DIR/nginx.conf:/etc/nginx/conf.d/default.conf:ro \
      nginx:1.27-alpine >/dev/null
  else
    ln -sf $APP_DIR/nginx.conf /etc/nginx/conf.d/$NAME.conf
    nginx -t -q || {
      if [ -f nginx.conf.prev ]; then mv nginx.conf.prev nginx.conf; else rm -f /etc/nginx/conf.d/$NAME.conf; fi
      echo 'The new nginx config was rejected, so the previous one was kept.'; exit 1
    }
    systemctl reload nginx
  fi
  for i in 1 2 3 4 5 6 7 8 9 10; do
    { curl -fsS -o /dev/null http://127.0.0.1:$PORT/ || wget -qO /dev/null http://127.0.0.1:$PORT/; } 2>/dev/null && exit 0
    sleep 1
  done
  echo 'The app did not start.'; docker logs --tail 20 $NAME 2>/dev/null; exit 1
"

echo "==> Testing from this computer"
URL="http://$HOST:$PORT"
if ! curl -fsS -m 15 -o /dev/null "$URL/"; then
  echo "Running on the server, but $URL is not reachable. Open TCP port $PORT in the server's firewall."
  exit 1
fi
# 401 is the right answer here: the API was reached and wants a login.
CODE="$(curl -s -m 30 -o /dev/null -w '%{http_code}' "$URL/api/v1/auth/me/" || true)"
[ "$CODE" = 401 ] || { echo "The page works, but the API answered $CODE instead of 401."; exit 1; }
echo "Done: $URL"
