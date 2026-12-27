#!/bin/bash
# Runs a command on Linux, in Docker: linux/run.sh integritycore run propagation --source upstream/cassandra --seed 1
#   linux/run.sh pytest -q                                     the toolkit's own tests
#   linux/run.sh setup      copies the built source trees into a Docker volume (a mounted Mac folder would be far slower)
# Results land in runs/linux on this computer. Needs about 6 GB of memory for Docker.
set -euo pipefail
cd "$(dirname "$0")/.."
docker build -q -t integritycore-linux linux >/dev/null
mkdir -p runs/linux
go() { docker run --rm --name "ic-linux-${NAME:-$$}" --init --shm-size 1g -v integritycore-linux:/work/upstream -v "$PWD/integritycore:/work/integritycore:ro" -v "$PWD/tests:/work/tests:ro" -v "$PWD/pyproject.toml:/work/pyproject.toml:ro" -v "$PWD/evidence:/work/evidence:ro" -v "$PWD/.tools/releases:/work/releases:ro" -v "$PWD/runs/linux:/work/runs" "$@"; }
case "${1:-}" in
  setup) docker run --rm -u root -v integritycore-linux:/to -v "$PWD/upstream:/from:ro" -v "$PWD/.tools/m2:/m2:ro" integritycore-linux sh -c 'cp -a /from/. /to/ && mkdir -p /to/.m2 && cp -a /m2/. /to/.m2/ && chown -R ic /to' ;;
  integritycore) shift; go integritycore-linux python3 -c 'import sys; from integritycore.cli import main; sys.exit(main())' "$@" ;;
  "") sed -n 2,5p "$0"; exit 2 ;;
  *) go integritycore-linux "$@" ;;
esac
