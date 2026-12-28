#!/bin/bash
# On a clean Linux machine: builds Cassandra without and with the patch in upstream/. Usage: linux/setup-x86.sh [COMMIT]
# For the commit the patch was tested on, the patched source must be exactly the tested one.
set -euo pipefail
cd "$(dirname "$0")/.."
base=c2432d3e5ce6734d5fd0228838b1ee3db2dd5459 tested=3b710537e852363ad6cead41bf2d083ced75759a ref=${1:-$base}
git clone -q --recurse-submodules https://github.com/apache/cassandra.git upstream/cassandra
git -C upstream/cassandra checkout -q --recurse-submodules "$ref"
cp -R upstream/cassandra upstream/patched
me=(-c user.name=test -c user.email=test@test.invalid)
if [ "$ref" = "$base" ]; then git -C upstream/patched "${me[@]}" am -q ../../contribution/CASSANDRA-12682.patch
else # another version: the same source changes; its two change logs differ, of course
  git -C upstream/patched update-index -q --refresh # the copy has new timestamps
  git -C upstream/patched apply --index --exclude=CHANGES.txt --exclude=NEWS.txt ../../contribution/CASSANDRA-12682.patch
  git -C upstream/patched "${me[@]}" commit -qm "CASSANDRA-12682 on $ref"
fi
if [ "$ref" = "$base" ]; then [ "$(git -C upstream/patched rev-parse 'HEAD^{tree}')" = "$tested" ] || { echo "not the tested source" >&2; exit 1; }; echo "patched source is the tested one"; fi
for t in cassandra patched; do (cd "upstream/$t" && ant -q jar > build.log 2>&1 || { tail -40 build.log; exit 1; }); done
