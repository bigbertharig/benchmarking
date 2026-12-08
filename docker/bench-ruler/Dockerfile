FROM bench-reasoning:latest
LABEL daedalmap.benchmark.contract="campaign-v1"
RUN pip install --no-cache-dir wonderwords==2.2.0
COPY run_ruler.py /opt/bench/run_ruler.py
ENTRYPOINT ["python3", "/opt/bench/run_ruler.py"]
