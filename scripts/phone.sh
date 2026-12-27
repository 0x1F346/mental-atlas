#!/usr/bin/env bash
# The phone app (D-181), on the owner's own computer. See docs/PHONE.md.
#   scripts/phone.sh ios       build the app and open it in Xcode
#   scripts/phone.sh android   build the app and open it in Android Studio
#   scripts/phone.sh serve     answer phones on the home network, over https
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

# Capacitor's own command needs Node 24. The rest of the app does not, so it is fetched
# for this one use where the computer has an older one.
cap() {
  cd "${ROOT}/web"
  if [ "$(node -p 'Number(process.versions.node.split(".")[0])')" -ge 24 ]; then
    node node_modules/@capacitor/cli/bin/capacitor "$@"
  else
    npx -y -p node@24 node node_modules/@capacitor/cli/bin/capacitor "$@"
  fi
}

build() {
  (cd "${ROOT}/web" && pnpm install --frozen-lockfile && pnpm build:app)
  (cap sync "$1")
}

serve() {
  command -v mkcert >/dev/null || {
    echo "mkcert makes the certificate that lets a phone trust this computer. Install it first:" >&2
    echo "  brew install mkcert && mkcert -install" >&2
    exit 1
  }
  # Anyone on the same network can now try to sign in, so the password from the
  # instructions will not do.
  (cd "${ROOT}/backend" && uv run python -m atlas.cli phone-check)

  local name keep
  name="$(hostname -s | tr '[:upper:]' '[:lower:]').local"
  # Beside the owner's other keys and never in the repository.
  keep="${HOME}/.mental-atlas/phone"
  mkdir -p "${keep}"
  chmod 700 "${HOME}/.mental-atlas" "${keep}"
  [ -f "${keep}/${name}.pem" ] || (cd "${keep}" && mkcert -cert-file "${name}.pem" -key-file "${name}.key" "${name}")
  chmod 600 "${keep}/${name}.key"
  cat <<TXT

  The address of your atlas, for the phone:  ${name}:8443
  The certificate the phone has to trust:    $(mkcert -CAROOT)/rootCA.pem

  Only on a network you trust, such as your own at home. Stop it with Ctrl+C.

TXT
  cd "${ROOT}/backend"
  # Links to files are not written to a log.
  exec uv run uvicorn atlas.api.app:app --host 0.0.0.0 --port 8443 --no-access-log \
    --ssl-certfile "${keep}/${name}.pem" --ssl-keyfile "${keep}/${name}.key"
}

case "${1:-}" in
  ios | android)
    build "$1"
    cap open "$1"
    ;;
  serve) serve ;;
  *)
    sed -n '2,5p' "$0" >&2
    exit 1
    ;;
esac
