#!/bin/bash
# The parts of .github/workflows/cluster.yml, after linux/setup-x86.sh. A part goes on after a failure and reports it at the end.
set -uo pipefail
cd "$(dirname "$0")/.."
failed=0; try() { echo "::group::$*"; "$@" || { failed=1; echo "FAILED: $*"; }; echo "::endgroup::"; }
S=3026 B="--build original=upstream/cassandra --build patched-16k=upstream/patched"
mkdir -p runs; lscpu | head -20 > runs/machine.txt; free -h >> runs/machine.txt
java_tests() { # TARGET CLASS...: Cassandra's own test runner; a class that didn't run is a failure, too
  local target=$1 c; shift
  for c in "$@"; do
    (cd upstream/patched && ant "$target" "-Dtest.name=$c" > "../../runs/java-${c##*.}.log" 2>&1)
    grep -hE "Tests run|FAILED" "runs/java-${c##*.}.log" | tee -a runs/java.txt
    grep -qE "Tests run: [1-9][0-9]*, Failures: 0, Errors: 0" "runs/java-${c##*.}.log" && ! grep -qE "Failures: [1-9]|Errors: [1-9]" "runs/java-${c##*.}.log" || return 1
  done
}
old() { # VERSION: files written by a released version
  curl -fsSL -o c.tgz "https://archive.apache.org/dist/cassandra/$1/apache-cassandra-$1-bin.tar.gz" &&
  echo "$(curl -fsSL "https://archive.apache.org/dist/cassandra/$1/apache-cassandra-$1-bin.tar.gz.sha512" | tr -d '\n ' | grep -oiE '[0-9a-f]{128}' | head -1)  c.tgz" | sha512sum -c - && tar xzf c.tgz &&
  integritycore compatibility --old "apache-cassandra-$1" --old-java "$JAVA_HOME_11_X64" --source upstream/patched --label "x86-patched-$1" --seed $S
}
case "$1" in
  spread) for e in propagation compaction random-faults; do try linux/expect.sh $e $S; done
          for c in noop lz4; do try integritycore run propagation --source upstream/cassandra --label x86-original-$c --compression $c --seed $S; done ;;
  recover) for e in recovery streaming; do try linux/expect.sh $e $S; done; try linux/expect.sh recovery 3027 ;;
  chaos) try linux/expect.sh chaos $S --seconds 900 # a restart takes most of a minute here: a short run would inject nothing
    ;;
  soak) try integritycore run chaos --source upstream/patched --label x86-soak --seed 3027 --seconds 3600 --keep ;;
  soak-original) try integritycore run chaos --source upstream/cassandra --label x86-soak-original --seed 3027 --seconds 3600 --keep ;;
  soak-lz4) try integritycore run chaos --source upstream/cassandra --label x86-soak-original-lz4 --compression lz4 --seed 3027 --seconds 3600 --keep ;;
  old-files) for v in 4.0.21 4.1.12 5.0.9; do try old $v; done ;;
  java) try java_tests testsome org.apache.cassandra.io.sstable.SilentCorruptionTest org.apache.cassandra.io.util.ChecksummedChunkReaderTest org.apache.cassandra.io.compress.CompressedSequentialWriterTest org.apache.cassandra.io.sstable.ScrubTest
        try java_tests test-jvm-dtest-some org.apache.cassandra.distributed.test.CorruptionPropagationTest ;;
  bench-disk) try integritycore bench $B --compression off noop lz4 --rounds 5 --rows 400000 --warmup 10 --seconds 15 --evict-ms 25 --out runs/bench-x86-disk.json ;;
  bench-cached) try integritycore bench $B --compression off noop lz4 --rounds 5 --rows 400000 --warmup 10 --seconds 15 --out runs/bench-x86-cached.json ;;
  *) echo "unknown part $1" >&2; exit 2 ;;
esac
{ free -m; df -h /tmp; sudo dmesg | grep -iE "out of memory|killed process" || echo "no memory kills"; } > runs/after.txt 2>&1
# the servers' logs, of failed runs and of those with --keep; the others delete their cluster
(shopt -s nullglob; cd /tmp; l=(integritycore-*/cluster/node*/{console.log*,logs/*}); [ ${#l[@]} = 0 ] || tar czf "$OLDPWD/runs/logs.tar.gz" "${l[@]}")
exit $failed
