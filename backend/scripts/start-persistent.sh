#!/bin/sh
set -eu
# Only the API pre-deploy job runs migrations and initial bootstrap.
case "${DATABASE_URL:-}" in
  postgresql://*|postgres://*) export BCC_DATABASE_URL="postgresql+asyncpg://${DATABASE_URL#*://}" ;;
  *) echo 'Managed PostgreSQL DATABASE_URL is required.' >&2; exit 1 ;;
esac
: "${BCC_REDIS_URL:?Shared Key Value is required}"
export BCC_MOBILE_EPHEMERAL_STORE=false BCC_RENDER_TELEGRAM_TEST=false
# The wallet has no pre-deploy job: apply pending migrations itself when asked to.
migrate_if_asked() {
  if [ "${BCC_MIGRATE_ON_START:-false}" = true ]; then
    alembic upgrade head
  fi
}
case "${1:-api}" in
  migrate)
    alembic upgrade head
    python -m scripts.bootstrap_demo
    ;;
  api)
    migrate_if_asked
    python -m scripts.seed_soc_demo || echo 'SOC demo seed failed; starting without it' >&2
    exec uvicorn app.mobile_gateway.app:factory --factory --host 0.0.0.0 --port "${PORT:-10000}"
    ;;
  staging-api)
    # Migrations are applied to the new database by the authorized operator first.
    # This guard refuses the core database and an occupied cache before first seed.
    python -m scripts.prepare_staging
    exec uvicorn app.mobile_gateway.app:factory --factory --host 0.0.0.0 --port "${PORT:-10000}"
    ;;
  worker)
    if [ "${BCC_INTEGRATIONS_TELEGRAM_MODE:-fake}" = test ]; then
      exec python -m app.integrations.telegram.hosted
    fi
    exec python -m app.integrations.worker
    ;;
  all)
    # One container for both, when the plan has no spare service. Run exactly one replica.
    migrate_if_asked
    python -m scripts.seed_soc_demo || echo 'SOC demo seed failed; starting without it' >&2
    if [ "${BCC_INTEGRATIONS_TELEGRAM_MODE:-fake}" = test ]; then
      python -m app.integrations.telegram.hosted &
    else
      python -m app.integrations.worker &
    fi
    worker=$!
    uvicorn app.mobile_gateway.app:factory --factory --host 0.0.0.0 --port "${PORT:-10000}" &
    api=$!
    stopping=0
    trap 'stopping=1' TERM INT
    while [ "$stopping" = 0 ] && kill -0 "$worker" 2>/dev/null && kill -0 "$api" 2>/dev/null; do
      sleep 1 &
      wait $! || true
    done
    kill -TERM "$worker" "$api" 2>/dev/null || true
    wait "$worker" 2>/dev/null || true
    wait "$api" 2>/dev/null || true
    # Either process dying on its own is a failure, so the platform restarts both.
    [ "$stopping" = 1 ] || exit 1
    ;;
  *) echo 'Expected api, staging-api, migrate, worker or all.' >&2; exit 1 ;;
esac
