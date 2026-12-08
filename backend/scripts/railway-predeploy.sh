#!/bin/sh
# Railway pre-deploy for the wallet: create its database on the shared server, then migrate.
set -eu
python -m scripts.ensure_database
exec sh scripts/start-persistent.sh migrate
