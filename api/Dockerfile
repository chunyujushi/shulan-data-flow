FROM apache/spark:3.5.3 AS spark
FROM python:3.11-slim
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install --timeout 120 --retries 5 -r requirements.txt kafka-python==2.2.15 "psycopg[binary]"
COPY --from=spark /opt/spark /opt/spark
COPY --from=spark /opt/java/openjdk /opt/java/openjdk
ENV SPARK_HOME=/opt/spark PYTHONPATH=/opt/spark/python:/opt/spark/python/lib/py4j-0.10.9.7-src.zip
RUN ln -s $(find /opt/java/openjdk -name java -type f | head -1) /usr/local/bin/java && java -version
WORKDIR /app
COPY *.py .
CMD ["uvicorn","main:app","--host","0.0.0.0"]
