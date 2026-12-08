package com.campusconnect.student;

import static com.campusconnect.student.Models.*;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;
import tools.jackson.databind.json.JsonMapper;

@Repository
class StudentRepository {
    private static final String STUDENTS = "SELECT id, auth_user_id, matricule, first_name, last_name FROM students ";
    private static final String RECORDS = """
            SELECT ar.*, ay.code AS academic_year, po.faculty_label, po.program_label, po.level_label
            FROM academic_records ar JOIN academic_years ay ON ay.id = ar.academic_year_id
            JOIN program_offerings po ON po.id = ar.offering_id
            """;

    private final JdbcClient db;
    private final JsonMapper json;

    StudentRepository(JdbcClient db, JsonMapper json) {
        this.db = db;
        this.json = json;
    }

    Optional<Student> byAuthId(UUID id) {
        return db.sql(STUDENTS + "WHERE auth_user_id = :id").param("id", id)
                .query(StudentRepository::student).optional();
    }

    Student byId(UUID id) {
        return db.sql(STUDENTS + "WHERE id = :id").param("id", id).query(StudentRepository::student).optional()
                .orElseThrow(() -> ApiFailure.missing("STUDENT_NOT_FOUND", "Dossier étudiant introuvable."));
    }

    boolean insertStudent(UUID id, Identity profile) {
        return db.sql("""
                INSERT INTO students (id, auth_user_id, matricule, first_name, last_name)
                VALUES (:id, :auth, :matricule, :first, :last) ON CONFLICT DO NOTHING
                """).param("id", id).param("auth", profile.id()).param("matricule", profile.matricule())
                .param("first", profile.firstName()).param("last", profile.lastName()).update() == 1;
    }

    Student lockStudent(UUID id) {
        return db.sql(STUDENTS + "WHERE id = :id FOR UPDATE").param("id", id)
                .query(StudentRepository::student).single();
    }

    void updateIdentity(UUID id, Identity profile) {
        db.sql("UPDATE students SET first_name = :first, last_name = :last, updated_at = now() WHERE id = :id")
                .param("first", profile.firstName()).param("last", profile.lastName()).param("id", id).update();
    }

    Page<StudentSummary> students(String query, UUID yearId, UUID offeringId, AcademicStatus status, int page, int size) {
        String joinAndFilter = """
                FROM students s
                LEFT JOIN academic_years cy ON cy.is_current
                LEFT JOIN academic_records cr ON cr.student_id = s.id AND cr.academic_year_id = cy.id
                LEFT JOIN academic_records mr ON mr.student_id = s.id AND mr.academic_year_id = CAST(:year AS uuid)
                WHERE (lower(s.matricule) LIKE :prefix ESCAPE '!'
                    OR lower(concat(s.first_name, ' ', s.last_name)) LIKE :name ESCAPE '!'
                    OR lower(concat(s.last_name, ' ', s.first_name)) LIKE :name ESCAPE '!')
                AND (CAST(:year AS uuid) IS NULL OR mr.id IS NOT NULL)
                AND (CAST(:offering AS uuid) IS NULL OR mr.offering_id = :offering)
                AND (CAST(:status AS text) IS NULL OR mr.status = :status)
                """;
        String term = query.toLowerCase(Locale.ROOT).replace("!", "!!").replace("%", "!%").replace("_", "!_");
        var parameters = new java.util.HashMap<String, Object>();
        parameters.put("year", yearId);
        parameters.put("offering", offeringId);
        parameters.put("status", status == null ? null : status.name());
        parameters.put("prefix", term + "%");
        parameters.put("name", "%" + term + "%");
        long count = db.sql("SELECT count(*) " + joinAndFilter).params(parameters).query(Long.class).single();
        List<StudentSummary> items = db.sql("""
                SELECT s.id, s.matricule, s.first_name, s.last_name, mr.status AS matched,
                    CASE WHEN cy.id IS NULL THEN 'NO_CURRENT_YEAR'
                         WHEN cr.status = 'VALIDATED' THEN 'READY'
                         ELSE 'AWAITING_ASSIGNMENT' END AS record_state
                """ + joinAndFilter + " ORDER BY lower(s.last_name), lower(s.first_name), s.id LIMIT :size OFFSET :offset")
                .params(parameters).param("size", size).param("offset", (long) page * size)
                .query((row, i) -> {
                    String matched = row.getString("matched");
                    return new StudentSummary(uuid(row, "id"), row.getString("matricule"), row.getString("first_name"),
                            row.getString("last_name"), RecordState.valueOf(row.getString("record_state")),
                            matched == null ? null : AcademicStatus.valueOf(matched));
                }).list();
        return new Page<>(items, page, size, count);
    }

    Optional<Year> currentYear() {
        return db.sql("SELECT * FROM academic_years WHERE is_current").query(StudentRepository::year).optional();
    }

    List<Year> years() {
        return db.sql("SELECT * FROM academic_years ORDER BY code DESC").query(StudentRepository::year).list();
    }

    Year findYear(UUID id) {
        return db.sql("SELECT * FROM academic_years WHERE id = :id").param("id", id)
                .query(StudentRepository::year).optional()
                .orElseThrow(() -> ApiFailure.missing("YEAR_NOT_FOUND", "Année académique introuvable."));
    }

    boolean insertYear(UUID id, NewYear input) {
        return db.sql("""
                INSERT INTO academic_years (id, code, starts_on, ends_on)
                VALUES (:id, :code, :start, :end) ON CONFLICT (code) DO NOTHING
                """).param("id", id).param("code", input.code()).param("start", input.startsOn()).param("end", input.endsOn())
                .update() == 1;
    }

    void lockYearSelection() {
        // Verrou transactionnel commun, y compris si aucune année n’est encore courante.
        db.sql("SELECT pg_advisory_xact_lock(67288, 1)").query((row, i) -> true).single();
    }

    void setCurrentYear(UUID id) {
        db.sql("UPDATE academic_years SET is_current = false WHERE is_current").update();
        db.sql("UPDATE academic_years SET is_current = true WHERE id = :id").param("id", id).update();
    }

    List<Offering> offerings(UUID year) {
        return db.sql("""
                SELECT * FROM program_offerings WHERE academic_year_id = :year
                ORDER BY faculty_label, program_label, level_code, id
                """).param("year", year).query(StudentRepository::offering).list();
    }

    Optional<Offering> findOffering(UUID id, boolean lock) {
        return db.sql("SELECT * FROM program_offerings WHERE id = :id" + (lock ? " FOR UPDATE" : ""))
                .param("id", id).query(StudentRepository::offering).optional();
    }

    boolean insertOffering(UUID id, UUID year, NewOffering input) {
        return db.sql("""
                INSERT INTO program_offerings (id, academic_year_id, faculty_code, faculty_label, program_code,
                    program_label, level_code, level_label, active)
                VALUES (:id, :year, :facultyCode, :facultyLabel, :programCode, :programLabel, :levelCode, :levelLabel, :active)
                ON CONFLICT (academic_year_id, faculty_code, program_code, level_code) DO NOTHING
                """).param("id", id).param("year", year)
                .param("facultyCode", input.facultyCode().toUpperCase(Locale.ROOT)).param("facultyLabel", input.facultyLabel().strip())
                .param("programCode", input.programCode().toUpperCase(Locale.ROOT)).param("programLabel", input.programLabel().strip())
                .param("levelCode", input.levelCode().toUpperCase(Locale.ROOT)).param("levelLabel", input.levelLabel().strip())
                .param("active", input.active() == null || input.active()).update() == 1;
    }

    void setOfferingAvailability(UUID id, boolean active) {
        db.sql("UPDATE program_offerings SET active = :active WHERE id = :id")
                .param("active", active).param("id", id).update();
    }

    List<AcademicRecord> records(UUID student) {
        return db.sql(RECORDS + "WHERE ar.student_id = :student ORDER BY ay.code DESC, ar.id")
                .param("student", student).query(StudentRepository::record).list();
    }

    AcademicRecord record(UUID student, UUID year) {
        return db.sql(RECORDS + "WHERE ar.student_id = :student AND ar.academic_year_id = :year")
                .param("student", student).param("year", year).query(StudentRepository::record).optional()
                .orElseThrow(() -> ApiFailure.missing("RECORD_NOT_FOUND", "Rattachement annuel introuvable."));
    }

    boolean insertRecord(UUID id, UUID student, UUID year, UUID offering) {
        return db.sql("""
                INSERT INTO academic_records (id, student_id, academic_year_id, offering_id, status, version)
                VALUES (:id, :student, :year, :offering, 'DRAFT', 1)
                ON CONFLICT (student_id, academic_year_id) DO NOTHING
                """).param("id", id).param("student", student).param("year", year).param("offering", offering).update() == 1;
    }

    boolean updateRecord(UUID id, int version, UUID offering, AcademicStatus status) {
        return db.sql("""
                UPDATE academic_records SET offering_id = :offering, status = :status, version = version + 1,
                    updated_at = now(), validated_at = CASE WHEN :status = 'VALIDATED'
                        THEN coalesce(validated_at, now()) ELSE NULL END
                WHERE id = :id AND version = :version
                """).param("id", id).param("version", version).param("offering", offering)
                .param("status", status.name()).update() == 1;
    }

    void audit(UUID student, UUID actor, String type, UUID target, String action, Map<String, ?> changes, String reason) {
        db.sql("""
                INSERT INTO student_audit_events (id, student_id, actor_auth_user_id, target_type, target_id,
                    action, changes, reason, request_id)
                VALUES (:id, :student, :actor, :type, :target, :action, cast(:changes AS jsonb), :reason, :request)
                """).param("id", UUID.randomUUID()).param("student", student).param("actor", actor)
                .param("type", type).param("target", target).param("action", action)
                .param("changes", json.writeValueAsString(changes)).param("reason", reason)
                .param("request", RequestContext.id()).update();
    }

    Page<AuditEvent> auditEvents(UUID student, int page, int size) {
        long count = db.sql("SELECT count(*) FROM student_audit_events WHERE student_id = :student")
                .param("student", student).query(Long.class).single();
        List<AuditEvent> events = db.sql("""
                SELECT * FROM student_audit_events WHERE student_id = :student
                ORDER BY occurred_at DESC, id DESC LIMIT :size OFFSET :offset
                """).param("student", student).param("size", size).param("offset", (long) page * size)
                .query((row, i) -> new AuditEvent(uuid(row, "id"), uuid(row, "actor_auth_user_id"),
                        row.getString("target_type"), uuid(row, "target_id"), row.getString("action"),
                        json.readTree(row.getString("changes")), row.getString("reason"), row.getString("request_id"),
                        row.getObject("occurred_at", OffsetDateTime.class))).list();
        return new Page<>(events, page, size, count);
    }

    private static Student student(ResultSet row, int i) throws SQLException {
        return new Student(uuid(row, "id"), uuid(row, "auth_user_id"), row.getString("matricule"),
                row.getString("first_name"), row.getString("last_name"));
    }

    private static Year year(ResultSet row, int i) throws SQLException {
        return new Year(uuid(row, "id"), row.getString("code"), row.getObject("starts_on", LocalDate.class),
                row.getObject("ends_on", LocalDate.class), row.getBoolean("is_current"));
    }

    private static Offering offering(ResultSet row, int i) throws SQLException {
        return new Offering(uuid(row, "id"), uuid(row, "academic_year_id"), row.getString("faculty_code"),
                row.getString("faculty_label"), row.getString("program_code"), row.getString("program_label"),
                row.getString("level_code"), row.getString("level_label"), row.getBoolean("active"));
    }

    private static AcademicRecord record(ResultSet row, int i) throws SQLException {
        return new AcademicRecord(uuid(row, "id"), uuid(row, "academic_year_id"), row.getString("academic_year"),
                uuid(row, "offering_id"), row.getString("faculty_label"), row.getString("program_label"),
                row.getString("level_label"), AcademicStatus.valueOf(row.getString("status")), row.getInt("version"),
                row.getObject("validated_at", OffsetDateTime.class), row.getObject("updated_at", OffsetDateTime.class));
    }

    private static UUID uuid(ResultSet row, String name) throws SQLException {
        return row.getObject(name, UUID.class);
    }
}
