-- Paiements. Montants en XAF : pas de décimales (NUMERIC(12,0)).
CREATE TABLE payments (
    id              UUID          PRIMARY KEY,
    user_id         UUID          NOT NULL,            -- claim "sub" du JWT (userId d'Auth), PAS l'id du profil Student
    matricule       VARCHAR(11),
    payer_email     VARCHAR(254),                      -- copiés à l'initiation : le webhook n'a pas de JWT
    payer_phone     VARCHAR(16)   NOT NULL,
    academic_year   VARCHAR(9)    NOT NULL,            -- ex. 2026-2027
    fee_type        VARCHAR(15)   NOT NULL,
    amount          NUMERIC(12,0) NOT NULL,
    currency        CHAR(3)       NOT NULL DEFAULT 'XAF',
    payment_method  VARCHAR(20)   NOT NULL,
    provider        VARCHAR(20)   NOT NULL,            -- fapshi | mock
    provider_ref    VARCHAR(64),                       -- transId renvoyé par l'agrégateur
    idempotency_key VARCHAR(64)   NOT NULL,            -- en-tête Idempotency-Key du client
    status          VARCHAR(12)   NOT NULL,
    failure_reason  VARCHAR(200),
    paid_at         TIMESTAMPTZ,
    version         BIGINT        NOT NULL DEFAULT 0,
    created_at      TIMESTAMPTZ   NOT NULL,
    updated_at      TIMESTAMPTZ   NOT NULL,
    CONSTRAINT ck_payments_amount   CHECK (amount >= 100),
    CONSTRAINT ck_payments_fee_type CHECK (fee_type IN ('TUITION', 'REGISTRATION', 'EXAM', 'LIBRARY')),
    CONSTRAINT ck_payments_method   CHECK (payment_method IN ('MTN_MOMO', 'ORANGE_MONEY')),
    CONSTRAINT ck_payments_status   CHECK (status IN ('PENDING', 'COMPLETED', 'FAILED', 'EXPIRED')),
    CONSTRAINT uq_payments_idempotency UNIQUE (user_id, idempotency_key)
);
CREATE UNIQUE INDEX uq_payments_provider_ref ON payments (provider_ref) WHERE provider_ref IS NOT NULL;
CREATE INDEX idx_payments_user_created   ON payments (user_id, created_at DESC);
CREATE INDEX idx_payments_status_created ON payments (status, created_at);
CREATE INDEX idx_payments_year_fee       ON payments (academic_year, fee_type);

-- Historique des changements de statut (audit : qui, quand, pourquoi).
CREATE TABLE payment_status_history (
    id          BIGSERIAL    PRIMARY KEY,
    payment_id  UUID         NOT NULL REFERENCES payments (id),
    from_status VARCHAR(12),
    to_status   VARCHAR(12)  NOT NULL,
    actor       VARCHAR(64)  NOT NULL,                 -- SYSTEM, WEBHOOK, RECONCILIATION ou userId d'un admin
    reason      VARCHAR(200),
    created_at  TIMESTAMPTZ  NOT NULL
);
CREATE INDEX idx_history_payment ON payment_status_history (payment_id, created_at);

-- Boîte d'envoi (Transactional Outbox) : l'événement est écrit dans la MÊME transaction que le
-- changement de statut, puis publié sur Kafka par un relais. Évite l'événement fantôme ou perdu.
CREATE TABLE outbox_events (
    id           UUID         PRIMARY KEY,
    aggregate_id UUID         NOT NULL,
    topic        VARCHAR(100) NOT NULL,
    event_key    VARCHAR(64)  NOT NULL,
    payload      JSONB        NOT NULL,
    created_at   TIMESTAMPTZ  NOT NULL,
    published_at TIMESTAMPTZ
);
CREATE INDEX idx_outbox_unpublished ON outbox_events (created_at) WHERE published_at IS NULL;
