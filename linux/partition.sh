#!/bin/sh
# Inside the container: the in-JVM cluster test of corruption during a network partition, on both builds.
for tree in cassandra-patched16 cassandra; do
  echo "== $tree"; cd /work/upstream/$tree
  ant -Dlocal.repository=/work/upstream/.m2 -Dmaven.repo.local=/work/upstream/.m2 test-jvm-dtest-some -Dtest.name=org.apache.cassandra.distributed.test.CorruptionPropagationTest 2>&1 | tee /work/runs/partition-$tree.log | grep -E "Tests run|FAILED|BUILD|error:|Testcase|Caused an ERROR|AssertionError" | cut -c1-300
done
