CREATE TABLE students (
    id uuid PRIMARY KEY,
    auth_user_id uuid NOT NULL UNIQUE,
    matricule varchar(32) NOT NULL UNIQUE,
    first_name varchar(100) NOT NULL,
    last_name varchar(100) NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE academic_years (
    id uuid PRIMARY KEY,
    code varchar(9) NOT NULL UNIQUE,
    starts_on date NOT NULL,
    ends_on date NOT NULL CHECK (ends_on > starts_on),
    is_current boolean NOT NULL DEFAULT false
);

CREATE UNIQUE INDEX academic_years_one_current ON academic_years (is_current) WHERE is_current;

CREATE TABLE program_offerings (
    id uuid PRIMARY KEY,
    academic_year_id uuid NOT NULL REFERENCES academic_years(id),
    faculty_code varchar(32) NOT NULL,
    faculty_label varchar(120) NOT NULL,
    program_code varchar(32) NOT NULL,
    program_label varchar(120) NOT NULL,
    level_code varchar(32) NOT NULL,
    level_label varchar(120) NOT NULL,
    active boolean NOT NULL DEFAULT true,
    UNIQUE (academic_year_id, faculty_code, program_code, level_code),
    UNIQUE (id, academic_year_id)
);

CREATE TABLE academic_records (
    id uuid PRIMARY KEY,
    student_id uuid NOT NULL REFERENCES students(id),
    academic_year_id uuid NOT NULL REFERENCES academic_years(id),
    offering_id uuid NOT NULL,
    status varchar(12) NOT NULL CHECK (status IN ('DRAFT', 'VALIDATED')),
    version integer NOT NULL CHECK (version >= 1),
    validated_at timestamptz,
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (student_id, academic_year_id),
    FOREIGN KEY (offering_id, academic_year_id) REFERENCES program_offerings(id, academic_year_id),
    CHECK ((status = 'VALIDATED') = (validated_at IS NOT NULL))
);

CREATE TABLE student_audit_events (
    id uuid PRIMARY KEY,
    student_id uuid REFERENCES students(id),
    actor_auth_user_id uuid NOT NULL,
    target_type varchar(32) NOT NULL,
    target_id uuid NOT NULL,
    action varchar(48) NOT NULL,
    changes jsonb NOT NULL,
    reason varchar(500),
    request_id varchar(64) NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE INDEX academic_record_filters ON academic_records (academic_year_id, status, offering_id);
CREATE INDEX students_name_sort ON students (lower(last_name), lower(first_name), id);
CREATE INDEX students_matricule_prefix ON students (lower(matricule) text_pattern_ops);
CREATE INDEX student_audit_recent ON student_audit_events (student_id, occurred_at DESC, id DESC);
