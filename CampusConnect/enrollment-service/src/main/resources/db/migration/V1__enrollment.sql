CREATE SEQUENCE application_reference;
CREATE SEQUENCE enrollment_reference;

CREATE TABLE campaigns (
    id uuid PRIMARY KEY,
    year_id uuid NOT NULL,
    offering_id uuid NOT NULL,
    code varchar(40) NOT NULL,
    state varchar(20) NOT NULL CHECK (state IN ('BROUILLON','PUBLIEE','FERMEE')),
    opens_at timestamptz NOT NULL,
    closes_at timestamptz NOT NULL CHECK (closes_at > opens_at),
    version integer NOT NULL CHECK (version >= 1),
    policy_version integer NOT NULL CHECK (policy_version >= 1),
    offer jsonb NOT NULL,
    settings jsonb NOT NULL,
    UNIQUE (year_id, offering_id, code)
);
CREATE TABLE campaign_policies (
    campaign_id uuid NOT NULL REFERENCES campaigns(id),
    version integer NOT NULL,
    policy jsonb NOT NULL,
    PRIMARY KEY (campaign_id, version)
);
CREATE TABLE applications (
    id uuid PRIMARY KEY,
    reference varchar(40) NOT NULL UNIQUE,
    campaign_id uuid NOT NULL REFERENCES campaigns(id),
    type varchar(30) NOT NULL CHECK (type IN ('FIRST_ADMISSION','REENROLLMENT')),
    state varchar(20) NOT NULL CHECK (state IN ('BROUILLON','SOUMIS','EN_INSTRUCTION','A_CORRIGER','APPROUVE','REFUSE','FINALISE','RETIRE')),
    owner_id uuid,
    student_id uuid,
    applicant_key varchar(300),
    policy_version integer NOT NULL,
    version integer NOT NULL,
    submitted_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    data jsonb NOT NULL,
    FOREIGN KEY (campaign_id, policy_version) REFERENCES campaign_policies(campaign_id, version)
);
CREATE UNIQUE INDEX one_active_application ON applications(owner_id,campaign_id,type)
    WHERE owner_id IS NOT NULL AND state NOT IN ('REFUSE','RETIRE');
CREATE UNIQUE INDEX one_unlinked_applicant ON applications(campaign_id,type,applicant_key)
    WHERE owner_id IS NULL AND applicant_key IS NOT NULL AND state NOT IN ('REFUSE','RETIRE');
CREATE INDEX application_queue ON applications(campaign_id,state,created_at DESC,id);
CREATE INDEX application_owner ON applications(owner_id,created_at DESC,id);
CREATE TABLE application_revisions (
    application_id uuid NOT NULL REFERENCES applications(id),
    version integer NOT NULL,
    submitted_at timestamptz NOT NULL,
    snapshot jsonb NOT NULL,
    PRIMARY KEY (application_id,version)
);
CREATE TABLE documents (
    id uuid PRIMARY KEY,
    application_id uuid NOT NULL REFERENCES applications(id),
    type varchar(40) NOT NULL,
    version integer NOT NULL CHECK (version >= 1),
    media_type varchar(40) NOT NULL,
    original_name varchar(180) NOT NULL,
    state varchar(20) NOT NULL CHECK (state IN ('QUARANTINE','VALIDATED')),
    content bytea NOT NULL CHECK (octet_length(content) BETWEEN 1 AND 5242880),
    uploaded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (application_id,type,version)
);
CREATE TABLE application_checks (
    application_id uuid NOT NULL REFERENCES applications(id),
    type varchar(40) NOT NULL,
    state varchar(10) NOT NULL CHECK (state IN ('PENDING','VERIFIED','REJECTED')),
    evidence varchar(160),
    verification_date date,
    reason varchar(500),
    actor uuid NOT NULL,
    PRIMARY KEY (application_id,type)
);
CREATE UNIQUE INDEX unique_verified_payment ON application_checks(lower(evidence))
    WHERE type='PAYMENT' AND state='VERIFIED';
CREATE TABLE enrollments (
    id uuid PRIMARY KEY,
    reference varchar(40) NOT NULL UNIQUE,
    application_id uuid NOT NULL UNIQUE REFERENCES applications(id),
    student_id uuid NOT NULL,
    owner_id uuid NOT NULL,
    year_id uuid NOT NULL,
    offering_id uuid NOT NULL,
    start_date date NOT NULL,
    program_key text NOT NULL,
    status varchar(12) NOT NULL CHECK (status IN ('ACTIVE','ANNULEE')),
    student_version integer NOT NULL CHECK (student_version >= 1),
    offer jsonb NOT NULL,
    holder jsonb NOT NULL,
    finalized_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE UNIQUE INDEX one_annual_enrollment ON enrollments(student_id,year_id) WHERE status='ACTIVE';
CREATE INDEX enrollment_history ON enrollments(student_id,program_key,start_date);
CREATE TABLE subject_catalogs (
    campaign_id uuid NOT NULL REFERENCES campaigns(id),
    version integer NOT NULL,
    data jsonb NOT NULL,
    PRIMARY KEY (campaign_id,version)
);
CREATE TABLE subject_selections (
    enrollment_id uuid NOT NULL REFERENCES enrollments(id),
    term_id varchar(40) NOT NULL,
    catalog_version integer NOT NULL,
    version integer NOT NULL,
    state varchar(12) NOT NULL CHECK (state IN ('DRAFT','CONFIRMED')),
    subject_ids jsonb NOT NULL,
    snapshot jsonb,
    PRIMARY KEY (enrollment_id,term_id)
);
CREATE TABLE audit_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    resource_id uuid NOT NULL,
    actor_id uuid NOT NULL,
    action varchar(45) NOT NULL,
    details jsonb NOT NULL,
    request_id varchar(64) NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX audit_resource ON audit_events(resource_id,id DESC);
CREATE TABLE idempotency_requests (
    actor_id uuid NOT NULL,
    action varchar(100) NOT NULL,
    key varchar(128) NOT NULL,
    fingerprint varchar(64) NOT NULL,
    resource_id uuid,
    response jsonb,
    PRIMARY KEY(actor_id,action,key)
);
