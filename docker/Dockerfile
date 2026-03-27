FROM python:3.12-slim

RUN apt-get update \
  && apt-get install -y --no-install-recommends git \
  && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir hunter

COPY tracer/hunter_csv.py /opt/tracer/hunter_csv.py
COPY tracer/csv_schema.json /opt/tracer/csv_schema.json
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

WORKDIR /work

VOLUME ["/out"]

ENV REPO_DIR=/work/repo
ENV TRACE_CSV=/out/trace.csv

ENTRYPOINT ["/entrypoint.sh"]
