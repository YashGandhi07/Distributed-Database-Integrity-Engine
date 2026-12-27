#!/bin/sh
# Inside the container: Cassandra's test classes for this change. Usage: linux/javatests.sh TREE CLASS...
cd "/work/upstream/$1" && shift
for c in "$@"; do
  echo "== $c"
  ant -Dlocal.repository=/work/upstream/.m2 -Dmaven.repo.local=/work/upstream/.m2 testsome "-Dtest.name=$c" 2>&1 | grep -E "Tests run|FAILED|BUILD|RESULT|error:|Testcase.*FAIL|Caused an ERROR" | cut -c1-330
done
