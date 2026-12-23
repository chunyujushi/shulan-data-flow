FROM dataflow-flink:latest AS flink
FROM dataflow-api:latest
COPY --from=flink /opt/flink /opt/flink
ENV FLINK_HOME=/opt/flink JAVA_HOME=/opt/java/openjdk
RUN --mount=type=cache,target=/root/.cache/pip pip install --timeout 90 --no-deps apache-flink==1.19.1 py4j==0.10.9.7 cloudpickle pemja==0.4.1 find-libpython pymysql apache-beam==2.54.0
ADD https://repo.maven.apache.org/maven2/org/apache/flink/flink-connector-jdbc/3.2.0-1.19/flink-connector-jdbc-3.2.0-1.19.jar /opt/flink/lib/jdbc.jar
ADD https://repo.maven.apache.org/maven2/com/mysql/mysql-connector-j/8.4.0/mysql-connector-j-8.4.0.jar /opt/flink/lib/mysql.jar
CMD ["python","-u","/energy/run.py"]
RUN pip install ruamel.yaml==0.18.6 cryptography
