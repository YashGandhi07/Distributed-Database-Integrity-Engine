#!/bin/bash
# Runs one experiment on both builds: linux/expect.sh EXPERIMENT SEED [arguments]. The patched build must hold every check. The original
# may violate them (status 1), but a run that failed itself (2) counts for neither.
set -uo pipefail
e=$1 seed=$2; shift 2
integritycore run "$e" --source upstream/cassandra --label x86-original --seed "$seed" "$@"; o=$?
integritycore run "$e" --source upstream/patched --label x86-patched --seed "$seed" "$@"; p=$?
echo "$e: original status $o, patched status $p"
[ "$o" -le 1 ] && [ "$p" -eq 0 ]
