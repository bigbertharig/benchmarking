FROM python:3.12-slim
LABEL daedalmap.benchmark.contract="campaign-v1"
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir absl-py langdetect nltk immutabledict spacy emoji syllapy
COPY run_ifbench.py /opt/bench/run_ifbench.py
ENTRYPOINT ["python3", "/opt/bench/run_ifbench.py"]
