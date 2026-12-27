# Linux with what Cassandra and the toolkit need. The source trees come from a volume, see run.sh.
FROM eclipse-temurin:17-jdk
# Cassandra 4.0 and 4.1 need Java 11
COPY --from=eclipse-temurin:11-jdk /opt/java/openjdk /opt/java11
RUN apt-get update -q && apt-get install -yq --no-install-recommends python3 python3-venv git procps ant ant-optional && rm -rf /var/lib/apt/lists/*
# cqlsh supports Python up to 3.13; Ubuntu has a newer one
COPY --from=python:3.13-slim /usr/local /opt/python3.13
RUN echo /opt/python3.13/lib > /etc/ld.so.conf.d/python3.13.conf && ldconfig
RUN python3 -m venv /venv && /venv/bin/pip -q install "cassandra-driver>=3.29" "pytest>=8" "hypothesis>=6"
RUN useradd -m ic && mkdir /work && chown ic /work
USER ic
ENV PATH=/venv/bin:$PATH CQLSH_PYTHON=/opt/python3.13/bin/python3.13 PYTHONDONTWRITEBYTECODE=1 LANG=C.UTF-8
WORKDIR /work
