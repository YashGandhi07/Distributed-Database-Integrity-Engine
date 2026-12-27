#!/bin/bash
# Cassandra's own tests around storage, on the patched build, in separate containers so that they cannot disturb each other.
# Usage: linux/regression.sh [TREE] [SHARDS]; about 2.5 GB of memory per shard. Results: runs/linux/regression-*.log
set -euo pipefail
cd "$(dirname "$0")/.."
tree=${1:-cassandra-patched16} shards=${2:-3} out=$PWD/runs/linux
docker build -q -t integritycore-linux linux >/dev/null
(cd "upstream/$tree" && find test/unit/org/apache/cassandra/{io,db/compaction,db/streaming,db/lifecycle,db/repair,streaming,cache,tools} -name '*Test.java' && cat ../../evidence/regression-classes.txt | sed 's#^#test/unit/#') |
  sed 's#^test/unit/##' | sort -u | while read -r c; do [ -f "upstream/$tree/test/unit/$c" ] && echo "$c"; done > "$out/regression-classes.txt"
for i in $(seq "$shards"); do
  awk -v n="$shards" -v i="$i" 'NR % n == i - 1' "$out/regression-classes.txt" > "$out/shard-$i.txt"
  docker run --rm --init --name "ic-regression-$i" --shm-size 1g --memory 2450m -v "$PWD/upstream/$tree:/from:ro" -v "$PWD/.tools/m2:/m2:ro" -v "$out:/out" integritycore-linux sh -c "
    cp -a /from /work/tree && cp -a /m2 /work/m2 && cd /work/tree && ant -Dlocal.repository=/work/m2 -Dmaven.repo.local=/work/m2 testclasslist -Dtest.classlistfile=/out/shard-$i.txt -Dtest.classlistprefix=unit" > "$out/regression-$i.log" 2>&1 &
done
wait
grep -h 'Testsuite:.*Tests run' "$out"/regression-[0-9]*.log | sort -u | awk -F'[:,]' '{r+=$3; f+=$5; e+=$7; s+=$9; n++} END {print n " classes, " r " tests, " f " failures, " e " errors, " s " skipped"}'
grep -hE 'Test org.*(FAILED|TIMEOUT|CRASHED)' "$out"/regression-[0-9]*.log | sort -u || true
