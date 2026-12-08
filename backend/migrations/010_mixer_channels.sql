CREATE TABLE broadcasts(code text PRIMARY KEY, title text NOT NULL);
CREATE TABLE mixer_inputs(broadcast_code text REFERENCES broadcasts(code), code text NOT NULL, socket_ref text NOT NULL,
    max_gain_db float NOT NULL CHECK(max_gain_db BETWEEN 0 AND 20), max_delay_ms float NOT NULL CHECK(max_delay_ms BETWEEN 5 AND 2000),
    PRIMARY KEY(broadcast_code,code), UNIQUE(broadcast_code,socket_ref));
CREATE TABLE input_allocations(code text PRIMARY KEY, broadcast_code text NOT NULL, channel_code text NOT NULL,
    performer_ref text NOT NULL, starts_at timestamptz NOT NULL, ends_at timestamptz NOT NULL CHECK(ends_at>starts_at),
    FOREIGN KEY(broadcast_code,channel_code) REFERENCES mixer_inputs(broadcast_code,code));
CREATE INDEX allocation_channel_window ON input_allocations(broadcast_code,channel_code,starts_at,ends_at);
