CREATE TABLE ready_handovers(handover_code text PRIMARY KEY REFERENCES handovers(code),
    certificate_ref text NOT NULL UNIQUE, tested_steps jsonb NOT NULL CHECK(jsonb_typeof(tested_steps)='array'),
    signed_by text NOT NULL REFERENCES users(username), signed_at timestamptz NOT NULL DEFAULT now());
