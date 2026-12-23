import os, time, uuid, json, threading, traceback

os.environ["_python_worker_execution_mode"] = "process"
import pymysql, uvicorn
from fastapi import FastAPI, HTTPException
from kafka import KafkaProducer
from pyflink.table import TableEnvironment, EnvironmentSettings
from power import monitor, area, meter, start, wh

app = FastAPI()
lock = threading.Lock()
password = os.environ["ENERGY_PASSWORD"]


def sql(query, args=(), fetch=False):
    with pymysql.connect(
        host="energy-db",
        user="flow",
        password=password,
        database="energy",
        autocommit=True,
    ) as conn:
        with conn.cursor() as cur:
            cur.execute(query, args)
            if fetch:
                return cur.fetchall()


sql(
    "CREATE TABLE IF NOT EXISTS readings (rid varchar(32),z varchar(80),slot INT,n BIGINT,watts DOUBLE,PRIMARY KEY(rid,z,slot))"
)
sql(
    "CREATE TABLE IF NOT EXISTS runs (rid varchar(32) primary key,m varchar(64),e varchar(64),created datetime(6),payload LONGTEXT)"
)
sql(
    "UPDATE runs SET payload=JSON_SET(payload,'$.state','已中断') WHERE JSON_UNQUOTE(JSON_EXTRACT(payload,'$.state')) IN ('准备中','运行中')"
)


def work(q, rid):
    client = producer = None
    info = dict(state="准备中", rid=rid)

    def save():
        sql(
            "UPDATE runs SET payload=%s WHERE rid=%s",
            (json.dumps(info, ensure_ascii=False), rid),
        )

    try:
        frame, baseline = monitor(q, export=True)
        info.update(baseline)
        expected = {}
        for zone in info["zones"]:
            for i, (n, v) in enumerate(zip(zone.pop("counts"), zone.pop("energy"))):
                if n:
                    expected[zone["id"], i] = (n, v)
        save()
        producer = KafkaProducer(
            bootstrap_servers="kafka:9092",
            acks="all",
            linger_ms=20,
            max_in_flight_requests_per_connection=1,
        )
        topic = "energy-readings-v1"
        producer.partitions_for(topic)
        t = TableEnvironment.create(EnvironmentSettings.in_streaming_mode())
        t.get_config().set("parallelism.default", "1")
        t.execute_sql(f"""CREATE TABLE src(rid STRING,z STRING,slot INT,device STRING,wh DOUBLE) WITH (
        'connector'='kafka','topic'='{topic}','properties.bootstrap.servers'='kafka:9092',
        'properties.group.id'='energy-{rid}','scan.startup.mode'='earliest-offset','format'='json')""")
        t.execute_sql(f"""CREATE TABLE readings(rid STRING,z STRING,slot INT,n BIGINT,watts DOUBLE,PRIMARY KEY(rid,z,slot) NOT ENFORCED) WITH (
        'connector'='jdbc','url'='jdbc:mysql://energy-db:3306/energy?allowPublicKeyRetrieval=true&useSSL=false',
        'table-name'='readings','username'='flow','password'='{password}','sink.buffer-flush.max-rows'='1000','sink.buffer-flush.interval'='500ms')""")
        client = t.execute_sql(f"""INSERT INTO readings SELECT rid,z,slot,COUNT(*),SUM(amount) FROM
        (SELECT rid,z,slot,device,MAX(wh) AS amount FROM src WHERE rid='{rid}' GROUP BY rid,z,slot,device)
        GROUP BY rid,z,slot""").get_job_client()
        info.update(state="运行中", job=str(client.get_job_id()))
        save()
        origin = frame[start].min()
        sent = 0
        for when, part in frame.groupby(start):
            slot = int((when - origin).total_seconds() / 900)
            for z, d, v in part[[area, meter, wh]].itertuples(index=False, name=None):
                producer.send(
                    topic,
                    json.dumps(
                        dict(rid=rid, z=str(z), device=str(d), slot=slot, wh=float(v))
                    ).encode(),
                ).add_errback(lambda exc: print(type(exc)))
                sent += 1
            if slot % 16 == 0:
                producer.flush(30)
                info.update(sent=sent)
                save()
                time.sleep(0.55)
        producer.flush(30)
        info.update(sent=sent)
        save()
        for _ in range(120):
            actual = sql(
                "SELECT z,slot,n,watts FROM readings WHERE rid=%s", (rid,), True
            )
            if len(actual) == len(expected) and all(
                (z, i) in expected
                and expected[z, i][0] == n
                and abs(expected[z, i][1] - v) < 0.0001
                for z, i, n, v in actual
            ):
                info.update(state="已核验", verified=len(actual))
                break
            time.sleep(1)
        else:
            raise RuntimeError("verification timeout")
    except Exception:
        traceback.print_exc()
        info.update(state="执行失败")
    finally:
        try:
            save()
            if producer:
                producer.close(timeout=5)
            if client:
                client.cancel()
        finally:
            lock.release()


@app.post("/api/v1/power/stream")
def stream(q: dict):
    m, e = q["meters"], q["events"]
    if q.get("launch"):
        if not lock.acquire(False):
            raise HTTPException(409, "当前有任务正在运行")
        rid = uuid.uuid4().hex
        try:
            sql(
                "INSERT INTO runs VALUES(%s,%s,%s,NOW(6),%s)",
                (rid, m, e, json.dumps(dict(state="准备中"))),
            )
            threading.Thread(target=work, args=(q, rid), daemon=True).start()
        except Exception:
            lock.release()
            raise
    rows = sql(
        "SELECT rid,payload FROM runs WHERE m=%s AND e=%s ORDER BY created DESC LIMIT 1",
        (m, e),
        True,
    )
    if not rows:
        return dict(state="未运行")
    rid, payload = rows[0]
    res = json.loads(payload)
    data = sql("SELECT z,slot,n,watts FROM readings WHERE rid=%s", (rid,), True)
    if not data:
        return {k: v for k, v in res.items() if k != "zones"}
    size = max(i for z, i, n, v in data) + 1
    res["times"] = res["times"][:size]
    zones = {z["id"]: z for z in res["zones"]}
    for zone in zones.values():
        zone.update(energy=[None] * size, counts=[0] * size)
    for z, i, n, v in data:
        zones[z]["energy"][i] = v
        zones[z]["counts"][i] = n
    res["processed"] = sum(r[2] for r in data)
    return res


uvicorn.run(app, host="0.0.0.0", port=8100)
