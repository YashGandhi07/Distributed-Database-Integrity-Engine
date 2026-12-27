#!/bin/sh
# Inside the container: every experiment on the original and on the patched build, with a seed not used before.
S=${1:-2026}
ic() { python3 -c 'import sys; from integritycore.cli import main; sys.exit(main())' "$@"; }
for e in propagation compaction random-faults recovery chaos; do for b in original=cassandra patched=cassandra-patched16; do
  echo "== $e ${b%%=*}"; ic run "$e" --source "upstream/${b#*=}" --label "linux-${b%%=*}" --seed "$S" --out runs 2>&1 | tail -4
done; done
# The control: the same damage in tables that Cassandra compresses, with the unmodified build.
for c in noop lz4; do echo "== propagation original $c"; ic run propagation --source upstream/cassandra --label linux-original --seed "$S" --compression $c --out runs 2>&1 | tail -4; done
