FROM python:3.12-slim
LABEL daedalmap.benchmark.contract="campaign-v1"
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
COPY run_bfcl.py /opt/bench/run_bfcl.py
ENTRYPOINT ["python3", "/opt/bench/run_bfcl.py"]
