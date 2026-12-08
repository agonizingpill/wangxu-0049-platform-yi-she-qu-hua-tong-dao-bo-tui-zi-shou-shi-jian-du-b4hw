CREATE TABLE handovers(code text PRIMARY KEY, from_code text NOT NULL REFERENCES input_allocations(code),
    to_code text NOT NULL UNIQUE REFERENCES input_allocations(code), fit_id bigint NOT NULL, planned_by text NOT NULL REFERENCES users(username),
    FOREIGN KEY(to_code,fit_id) REFERENCES gesture_fits(allocation_code,id));
CREATE TABLE handover_observations(handover_code text REFERENCES handovers(code),
    phase text CHECK(phase IN ('mute','patch','restore')), source_ref text NOT NULL, measured_db float NOT NULL,
    measured_delay_ms float NOT NULL, artifact_ref text NOT NULL UNIQUE,
    recorded_by text NOT NULL REFERENCES users(username), PRIMARY KEY(handover_code,phase));
