CREATE TABLE known_gestures(code text PRIMARY KEY, travel float NOT NULL, gesture_ms int NOT NULL, holds int NOT NULL,
    approach float NOT NULL, gain_db float NOT NULL, delay_ms float NOT NULL);
CREATE TABLE gesture_fits(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    allocation_code text NOT NULL REFERENCES input_allocations(code),
    requested jsonb NOT NULL, suggested_gain_db float NOT NULL, suggested_delay_ms float NOT NULL,
    training_digest text NOT NULL CHECK(length(training_digest)=64), metrics jsonb NOT NULL, UNIQUE(allocation_code,id));
