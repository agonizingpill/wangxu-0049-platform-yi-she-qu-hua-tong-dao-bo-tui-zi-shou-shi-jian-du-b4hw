-- 月度换麦对账台账。
-- 账期（YYYY-MM）唯一：同一场账重跑复用同一笔账，
-- reconciliation_items 以 (run_period, handover_code) 唯一，每笔已签换麦只计一次。
-- 明细冻结签收回执里的原建议与现场复声读数；晚到的专家读数只会进入新的手势拟合，
-- 不会改写本台账或已签回执。
CREATE TABLE reconciliation_runs (
    period_key text PRIMARY KEY,
    period_start timestamptz NOT NULL,
    period_end timestamptz NOT NULL,
    gain_tolerance_db float NOT NULL CHECK (gain_tolerance_db >= 0),
    delay_tolerance_ms float NOT NULL CHECK (delay_tolerance_ms >= 0),
    min_samples integer NOT NULL CHECK (min_samples >= 1),
    status text NOT NULL CHECK (status IN ('compliant', 'breach', 'pending_supplement')),
    socket_count integer NOT NULL DEFAULT 0 CHECK (socket_count >= 0),
    item_count integer NOT NULL DEFAULT 0 CHECK (item_count >= 0),
    created_by text REFERENCES users(username),
    created_at timestamptz NOT NULL DEFAULT now(),
    rerun_count integer NOT NULL DEFAULT 0 CHECK (rerun_count >= 0)
);

CREATE TABLE reconciliation_items (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_period text NOT NULL REFERENCES reconciliation_runs(period_key),
    handover_code text NOT NULL REFERENCES handovers(code),
    broadcast_code text NOT NULL,
    socket_code text NOT NULL,
    socket_ref text NOT NULL,
    signed_at timestamptz NOT NULL,
    fit_id bigint NOT NULL,
    suggested_gain_db float NOT NULL,
    suggested_delay_ms float NOT NULL,
    measured_gain_db float NOT NULL,
    measured_delay_ms float NOT NULL,
    gain_deviation_db float NOT NULL,
    delay_deviation_ms float NOT NULL,
    gain_within boolean NOT NULL,
    delay_within boolean NOT NULL,
    verdict text NOT NULL CHECK (verdict IN ('within', 'breach')),
    UNIQUE (run_period, handover_code)
);

CREATE INDEX reconciliation_items_period_socket
    ON reconciliation_items(run_period, socket_code, signed_at, handover_code);
CREATE INDEX ready_handovers_signed_at ON ready_handovers(signed_at);
