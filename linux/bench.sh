ic() { python3 -c 'import sys; from integritycore.cli import main; sys.exit(main())' "$@"; }
B="--build original=upstream/cassandra --build patched-16k=upstream/cassandra-patched16"
ic bench $B --compression off noop lz4 --rounds 5 --rows 600000 --warmup 10 --seconds 15 --evict-ms 25 --out runs/bench-linux-disk.json
ic bench $B --compression off noop lz4 --rounds 5 --rows 600000 --warmup 10 --seconds 15 --out runs/bench-linux-cached.json
