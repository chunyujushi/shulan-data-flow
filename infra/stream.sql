SET 'execution.attached' = 'false';
CREATE TABLE events (
 sid STRING, category STRING, pt AS PROCTIME()
) WITH ('connector'='kafka','topic'='flow-in','properties.bootstrap.servers'='kafka:9092','properties.group.id'='flow-sql','scan.startup.mode'='latest-offset','format'='json');
CREATE TABLE metrics (
 sid STRING, category STRING, ts STRING, n BIGINT
) WITH ('connector'='kafka','topic'='flow-out','properties.bootstrap.servers'='kafka:9092','format'='json');
INSERT INTO metrics SELECT sid,category,CAST(window_end AS STRING),COUNT(*) FROM TABLE(TUMBLE(TABLE events, DESCRIPTOR(pt), INTERVAL '5' SECOND)) GROUP BY sid,category,window_start,window_end;
