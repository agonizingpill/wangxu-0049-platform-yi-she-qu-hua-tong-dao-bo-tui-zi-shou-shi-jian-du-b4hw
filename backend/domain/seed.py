"""Seed two separate mixer inputs and curated simulated expert gestures."""
from random import Random


def seed(conn):
    conn.execute("INSERT INTO broadcasts VALUES ('QUAY-LIVE','石埠广播冬场彩排') ON CONFLICT DO NOTHING")
    conn.execute("INSERT INTO mixer_inputs VALUES ('QUAY-LIVE','CH-01','SOCKET-Q1',6,350),"
                 "('QUAY-LIVE','CH-02','SOCKET-Q2',2,220) ON CONFLICT DO NOTHING")
    rng=Random(4921)
    rows=[]
    for i in range(48):
        travel,ms,holds,approach=rng.uniform(.03,.96),rng.randint(120,1450),rng.randrange(0,5),rng.uniform(-1,1)
        gain=-5+16*travel+1.6*approach+.2*holds+rng.uniform(-.2,.2)
        delay=30+.23*ms+30*holds+15*travel+rng.uniform(-4,4)
        rows.append((f"EXPERT-{i:03}",travel,ms,holds,approach,gain,delay))
    with conn.cursor() as cursor:
        cursor.executemany("INSERT INTO known_gestures VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",rows)
