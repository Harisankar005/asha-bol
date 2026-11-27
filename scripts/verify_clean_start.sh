#!/usr/bin/env bash
# ==============================================================================
# ASHA Bol - Clean Clone & Container Startup Verification Script
# Clones current repository into a temporary directory, launches via
# 'docker compose up -d' with NO .env file, verifies /health and / endpoints,
# and cleans up.
# ==============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_REPO="$(cd "${SCRIPT_DIR}/.." && pwd)"
TEMP_DIR="$(mktemp -d -t asha_bol_verify_XXXXXX)"

echo "==> [1/6] Created temporary directory: ${TEMP_DIR}"

cleanup() {
    echo "==> [6/6] Cleaning up and stopping containers..."
    if [ -d "${TEMP_DIR}" ]; then
        cd "${TEMP_DIR}" || true
        docker compose down -v --remove-orphans || true
        rm -rf "${TEMP_DIR}"
    fi
    echo "==> Done. Clean clone test finished."
}
trap cleanup EXIT INT TERM

echo "==> [2/6] Copying repository to temp directory (no .env)..."
git clone "${ROOT_REPO}" "${TEMP_DIR}/asha-bol"
cd "${TEMP_DIR}/asha-bol"

# Ensure NO .env file exists in the directory
rm -f .env

echo "==> [3/6] Starting container with 'docker compose up -d'..."
docker compose up -d --build

echo "==> [4/6] Waiting for service healthcheck at http://localhost:3000/health..."
MAX_RETRIES=30
RETRY_COUNT=0
HEALTHY=0

until [ $RETRY_COUNT -ge $MAX_RETRIES ]; do
    if curl -s -f "http://localhost:3000/health" | grep -q "healthy"; then
        echo "==> Health endpoint responded 200 OK and healthy!"
        HEALTHY=1
        break
    fi
    echo "    Waiting for service... (attempt $((RETRY_COUNT+1))/${MAX_RETRIES})"
    sleep 2
    RETRY_COUNT=$((RETRY_COUNT+1))
done

if [ $HEALTHY -ne 1 ]; then
    echo "ERROR: Service failed to report healthy within 60 seconds."
    docker compose logs
    exit 1
fi

echo "==> [5/6] Verifying main screen at http://localhost:3000/..."
INDEX_HTML=$(curl -s "http://localhost:3000/")
if echo "${INDEX_HTML}" | grep -q "ASHA Bol"; then
    echo "==> Verified! Main screen rendered 'ASHA Bol' successfully."
else
    echo "ERROR: Main screen did not return expected ASHA Bol application HTML."
    exit 1
fi

echo "==> SUCCESS: Clean start verification passed with zero configuration or keys!"
