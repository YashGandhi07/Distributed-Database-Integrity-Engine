"""Local clusters of real Cassandra processes, started from a source tree.

All nodes listen on 127.0.0.1 and differ in their ports, so no additional network interfaces are needed.
"""

from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import time
from pathlib import Path

from cassandra import ConsistencyLevel
from cassandra.cluster import EXEC_PROFILE_DEFAULT, Cluster as Driver, ExecutionProfile
from cassandra.policies import FallthroughRetryPolicy, WhiteListRoundRobinPolicy
from cassandra.connection import DefaultEndPoint

from . import sstable
from .faults import MARKER

STORAGE_PORT = 17000
NATIVE_PORT = 19042
JMX_PORT = 17199

CONFIG = """\
cluster_name: integritycore
num_tokens: 1
initial_token: {token}
partitioner: org.apache.cassandra.dht.Murmur3Partitioner
endpoint_snitch: SimpleSnitch
listen_address: 127.0.0.1
rpc_address: 127.0.0.1
storage_port: {storage}
native_transport_port: {native}
commitlog_sync: periodic
commitlog_sync_period_in_ms: 1000
disk_failure_policy: stop
data_file_directories: [{root}/data]
commitlog_directory: {root}/commitlog
hints_directory: {root}/hints
saved_caches_directory: {root}/saved_caches
cdc_raw_directory: {root}/cdc_raw
seed_provider:
  - class_name: org.apache.cassandra.locator.SimpleSeedProvider
    parameters: [{{seeds: "127.0.0.1:{seed}"}}]
{extra}
"""


class NodeExited(RuntimeError):
    pass


class Node:
    def __init__(self, cluster: "Cluster", index: int):
        self.cluster, self.index = cluster, index
        self.root = cluster.root / f"node{index}"
        self.storage_port, self.native_port, self.jmx_port = (p + cluster.port_offset + index
                                                              for p in (STORAGE_PORT, NATIVE_PORT, JMX_PORT))
        self.process: subprocess.Popen | None = None

    def configure(self) -> None:
        conf = self.root / "conf"
        shutil.copytree(self.cluster.source / "conf", conf)
        extra = "\n".join(f"{k}: {v}" for k, v in self.cluster.options.items())
        token = -(2**63) + (self.index - 1) * 2**64 // self.cluster.size
        (conf / "cassandra.yaml").write_text(CONFIG.format(
            token=token, storage=self.storage_port, native=self.native_port, seed=self.cluster[1].storage_port,
            root=self.root, extra=extra))
        env = conf / "cassandra-env.sh"
        # `configure_jmx 7199` since 5.1, `JMX_PORT="7199"` before
        text, changes = re.subn(r'(^\s*configure_jmx |^JMX_PORT=)"?7199"?', rf"\g<1>{self.jmx_port}", env.read_text(),
                                flags=re.MULTILINE)
        if not changes:
            raise RuntimeError(f"cannot set the JMX port in {env}")
        env.write_text(text)

    def _env(self, **extra: str) -> dict:
        java = {"JAVA_HOME": str(self.cluster.java_home.resolve())} if self.cluster.java_home else {}
        return dict(os.environ, CASSANDRA_HOME=str(self.cluster.source), CASSANDRA_CONF=str(self.root / "conf"), **java, **extra)

    def start(self, timeout: float = 120) -> None:
        env = self._env(CASSANDRA_LOG_DIR=str(self.root / "logs"), MAX_HEAP_SIZE=self.cluster.heap, HEAP_NEWSIZE="200M",
                   JVM_EXTRA_OPTS="-Dcassandra.skip_wait_for_gossip_to_settle=0 -Dcassandra.ring_delay_ms=2000 "
                                  f"-Dcassandra.storagedir={self.root}")
        with (self.root / "console.log").open("ab") as log:
            self.process = subprocess.Popen([self.cluster.source / "bin/cassandra", "-f"], env=env, stdout=log,
                                            stderr=log, start_new_session=True)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise NodeExited(f"node {self.index} exited, see {self.root}/console.log")
            try:
                with self.cluster.connect(self.index) as session:
                    if len(session.driver.metadata.all_hosts()) >= 1:
                        return
            except Exception:
                time.sleep(0.5)
        raise TimeoutError(f"node {self.index} did not start, see {self.root}/console.log")

    @property
    def pid(self) -> int:
        assert self.process is not None
        return self.process.pid

    def _signal(self, sig: int) -> None:
        if self.process is not None and self.process.poll() is None:
            os.killpg(self.process.pid, sig)

    def stop(self) -> None:
        """Clean shutdown."""
        self._signal(signal.SIGCONT)
        self._signal(signal.SIGTERM)
        self._wait()

    def kill(self) -> None:
        """Crash: whatever is not on disk is lost."""
        self._signal(signal.SIGKILL)
        self._wait()

    def pause(self) -> None:
        """The node stops responding but its connections stay open, as in a network partition."""
        self._signal(signal.SIGSTOP)

    def resume(self) -> None:
        self._signal(signal.SIGCONT)

    def _wait(self) -> None:
        if self.process is not None:
            try:
                self.process.wait(60)
            except subprocess.TimeoutExpired:
                os.killpg(self.process.pid, signal.SIGKILL)
                self.process.wait(30)
            self.process = None

    def nodetool(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        env = self._env()
        result = subprocess.run([self.cluster.source / "bin/nodetool", "-p", str(self.jmx_port), *args],
                                env=env, capture_output=True, text=True, timeout=300)
        if check and result.returncode:
            raise RuntimeError(f"nodetool {' '.join(args)} failed on node {self.index}: {result.stderr or result.stdout}")
        return result

    def tool(self, name: str, *args: str) -> subprocess.CompletedProcess:
        """Run an offline SSTable tool of the source tree; the node has to be stopped."""
        env = self._env(CASSANDRA_INCLUDE=str(self.cluster.source / "tools/bin/cassandra.in.sh"),
                   JVM_OPTS=f"-Dcassandra.storagedir={self.root}")
        script = next(p for p in (self.cluster.source / "bin" / name, self.cluster.source / "tools/bin" / name) if p.exists())
        return subprocess.run([script, *args], env=env, capture_output=True, text=True, timeout=600)

    def data_files(self, keyspace: str, table: str) -> list[Path]:
        return [f for d in sorted((self.root / "data" / keyspace).glob(f"{table}-*")) for f in sstable.data_files(d)]

    def log(self) -> str:
        path = self.root / "logs/system.log"
        return path.read_text(errors="replace") if path.exists() else ""


class Session:
    def __init__(self, driver: Driver):
        self.driver = driver
        self._session = driver.connect()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.driver.shutdown()

    def execute(self, query: str, args=None, cl: int = ConsistencyLevel.ALL):
        from cassandra.query import SimpleStatement
        return self._session.execute(SimpleStatement(query, consistency_level=cl), args)

    def prepare(self, query: str, cl: int):
        statement = self._session.prepare(query)
        statement.consistency_level = cl
        return statement

    def run(self, statement, args=()):
        return self._session.execute(statement, args)

    def run_async(self, statement, args=()):
        return self._session.execute_async(statement, args)


class Cluster:
    """Use as a context manager; all processes are stopped at the end. Data is kept unless `delete` is called."""

    def __init__(self, source: Path, root: Path, size: int = 3, heap: str = "768M", options: dict | None = None,
                 port_offset: int = 0, java_home: Path | None = None):
        self.source, self.root, self.size, self.heap = source.resolve(), root.resolve(), size, heap
        self.port_offset = port_offset  # different offsets allow clusters to run side by side
        self.options = {"auto_snapshot": "false"} | (options or {})
        self.java_home = java_home
        if not any(list((self.source / d).glob("apache-cassandra-*.jar")) for d in ("build", "lib")):
            raise FileNotFoundError(f"{self.source} is neither a built Cassandra source tree nor a release")
        self.nodes = [Node(self, i) for i in range(1, size + 1)]

    def __getitem__(self, index: int) -> Node:
        return self.nodes[index - 1]

    def __enter__(self):
        if self.root.exists() and any(self.root.iterdir()):
            raise FileExistsError(f"{self.root} is not empty")
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / MARKER).touch()
        try:
            for node in self.nodes:
                node.configure()
                node.start()
        except BaseException:
            self.stop()
            raise
        return self

    def __exit__(self, *_):
        self.stop()

    def stop(self) -> None:
        for node in self.nodes:
            node.kill()

    def delete(self) -> None:
        """Delete all files of the cluster."""
        if (self.root / MARKER).exists():
            shutil.rmtree(self.root)

    def connect(self, index: int = 1) -> Session:
        """Connect to one node only, so that it coordinates all requests of the session."""
        endpoint = DefaultEndPoint("127.0.0.1", self[index].native_port)
        profile = ExecutionProfile(load_balancing_policy=_OnlyEndpoint(endpoint), request_timeout=30,
                                   retry_policy=FallthroughRetryPolicy())
        return Session(Driver([endpoint], port=self[index].native_port, connect_timeout=10,
                              execution_profiles={EXEC_PROFILE_DEFAULT: profile}))


class _OnlyEndpoint(WhiteListRoundRobinPolicy):
    """The driver's allow list compares addresses only, but here all nodes have the same address."""

    def __init__(self, endpoint):
        super().__init__([endpoint.address])
        self._only = endpoint

    def distance(self, host):
        from cassandra.policies import HostDistance
        return HostDistance.LOCAL if host.endpoint == self._only else HostDistance.IGNORED

    def populate(self, cluster, hosts):
        super().populate(cluster, [h for h in hosts if h.endpoint == self._only])

    def on_up(self, host):
        if host.endpoint == self._only:
            super().on_up(host)

    def on_add(self, host):
        if host.endpoint == self._only:
            super().on_add(host)
