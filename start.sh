#!/bin/sh
# Runs the always-on worker (auto-restarted if it dies) beside the Streamlit dashboard.
mkdir -p "$(dirname "${DB_PATH:-data/ecogrid.db}")"
python -c "from ecogrid import db, auth, agency; db.connect(); auth.bootstrap_boss(); agency.register()"
( while true; do python worker.py; echo "worker exited; restarting in 5s" >&2; sleep 5; done ) &
exec streamlit run app.py --server.address=0.0.0.0 --server.port="${PORT:-8501}"
