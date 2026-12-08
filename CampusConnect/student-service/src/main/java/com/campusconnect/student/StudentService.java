package com.campusconnect.student;

import static com.campusconnect.student.Models.*;

import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.annotation.Isolation;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.support.TransactionTemplate;

@Service
class StudentService {
    private final StudentRepository repository;
    private final AuthClient auth;
    private final TransactionTemplate writes;
    private final TransactionTemplate snapshots;

    StudentService(StudentRepository repository, AuthClient auth, PlatformTransactionManager transactions) {
        this.repository = repository;
        this.auth = auth;
        writes = new TransactionTemplate(transactions);
        snapshots = new TransactionTemplate(transactions);
        snapshots.setReadOnly(true);
        snapshots.setIsolationLevel(Isolation.REPEATABLE_READ.value());
    }

    MyRecord mine(Jwt token) {
        return snapshots.execute(tx -> view(ownedRecord(token)));
    }

    Provisioned provision(Jwt token) {
        UUID authId = actor(token);
        var existing = repository.byAuthId(authId);
        if (existing.isPresent()) {
            return new Provisioned(mine(token), false);
        }
        Identity identity = auth.studentIdentity(token);
        boolean created = Boolean.TRUE.equals(writes.execute(tx -> {
            UUID id = UUID.randomUUID();
            if (repository.insertStudent(id, identity)) {
                repository.audit(id, authId, "STUDENT", id, "STUDENT_CREATED", Map.of(), null);
                return true;
            }
            Student matched = repository.byAuthId(authId).orElseThrow(StudentService::identityConflict);
            verifyMatricule(matched, identity.matricule());
            return false;
        }));
        return new Provisioned(mine(token), created);
    }

    MyRecord syncIdentity(Jwt token) {
        Student existing = ownedRecord(token);
        Identity identity = auth.studentIdentity(token);
        writes.executeWithoutResult(tx -> {
            Student current = repository.lockStudent(existing.id());
            verifyMatricule(current, identity.matricule());
            if (!current.firstName().equals(identity.firstName()) || !current.lastName().equals(identity.lastName())) {
                repository.updateIdentity(current.id(), identity);
                repository.audit(current.id(), actor(token), "STUDENT", current.id(), "IDENTITY_SYNCED",
                        Map.of("before", Map.of("firstName", current.firstName(), "lastName", current.lastName()),
                                "after", Map.of("firstName", identity.firstName(), "lastName", identity.lastName())), null);
            }
        });
        return mine(token);
    }

    @Transactional(readOnly = true, isolation = Isolation.REPEATABLE_READ)
    public Page<StudentSummary> students(String query, UUID year, UUID offering, AcademicStatus status, int page, int size) {
        if (year == null && (offering != null || status != null)) {
            throw ApiFailure.invalid("Choisissez une année pour filtrer par offre ou par statut.");
        }
        return repository.students(query.strip(), year, offering, status, page, size);
    }

    AdminRecord adminRecord(UUID id) {
        Student student = repository.byId(id);
        return new AdminRecord(id, student.matricule(), student.firstName(), student.lastName(), repository.records(id));
    }

    AcademicRecord record(UUID student, UUID year) {
        return repository.record(student, year);
    }

    @Transactional
    public AcademicRecord prepare(UUID student, NewRecord input, Jwt token) {
        repository.byId(student);
        requireActiveOffering(input.offeringId(), input.academicYearId());
        UUID id = UUID.randomUUID();
        if (!repository.insertRecord(id, student, input.academicYearId(), input.offeringId())) {
            throw ApiFailure.conflict("RECORD_EXISTS", "Un rattachement existe déjà pour cette année.");
        }
        repository.audit(student, actor(token), "ACADEMIC_RECORD", id, "DRAFT_CREATED",
                Map.of("offeringId", input.offeringId(), "academicYearId", input.academicYearId()), null);
        return record(student, input.academicYearId());
    }

    @Transactional
    public AcademicRecord changeDraft(UUID student, UUID year, UUID offering, String ifMatch, Jwt token) {
        AcademicRecord old = versionedRecord(student, year, ifMatch, AcademicStatus.DRAFT);
        return update(student, old, offering, AcademicStatus.DRAFT, "DRAFT_UPDATED", null, token);
    }

    @Transactional
    public AcademicRecord validate(UUID student, UUID year, String ifMatch, Jwt token) {
        AcademicRecord old = versionedRecord(student, year, ifMatch, AcademicStatus.DRAFT);
        return update(student, old, old.offeringId(), AcademicStatus.VALIDATED, "RECORD_VALIDATED", null, token);
    }

    @Transactional
    public AcademicRecord correct(UUID student, UUID year, Correction input, String ifMatch, Jwt token) {
        String reason = input.reason().strip();
        if (reason.length() < 5) {
            throw ApiFailure.invalid("Le motif doit contenir au moins cinq caractères.");
        }
        AcademicRecord old = versionedRecord(student, year, ifMatch, AcademicStatus.VALIDATED);
        if (old.offeringId().equals(input.offeringId())) {
            throw ApiFailure.invalid("Sélectionnez une offre différente pour corriger le rattachement.");
        }
        return update(student, old, input.offeringId(), AcademicStatus.VALIDATED, "RECORD_CORRECTED", reason, token);
    }

    @Transactional(readOnly = true, isolation = Isolation.REPEATABLE_READ)
    public Page<AuditEvent> audit(UUID student, int page, int size) {
        repository.byId(student);
        return repository.auditEvents(student, page, size);
    }

    private Student ownedRecord(Jwt token) {
        Student student = repository.byAuthId(actor(token)).orElseThrow(
                () -> ApiFailure.missing("STUDENT_NOT_FOUND", "Votre dossier étudiant n’a pas encore été créé."));
        verifyMatricule(student, token.getClaims().get("matricule"));
        return student;
    }

    private MyRecord view(Student student) {
        Year currentYear = repository.currentYear().orElse(null);
        List<AcademicRecord> published = repository.records(student.id()).stream()
                .filter(row -> row.status() == AcademicStatus.VALIDATED).toList();
        PublishedRecord currentRecord = published.stream().filter(row -> belongsToYear(row, currentYear))
                .findFirst().map(PublishedRecord::from).orElse(null);
        List<PublishedRecord> history = published.stream().filter(row -> !belongsToYear(row, currentYear))
                .map(PublishedRecord::from).toList();
        RecordState state = currentRecord != null ? RecordState.READY
                : currentYear == null ? RecordState.NO_CURRENT_YEAR : RecordState.AWAITING_ASSIGNMENT;
        return new MyRecord(student.id(), student.matricule(), student.firstName(), student.lastName(),
                currentYear, state, currentRecord, history);
    }

    private static boolean belongsToYear(AcademicRecord row, Year year) {
        return year != null && row.academicYearId().equals(year.id());
    }

    private AcademicRecord versionedRecord(UUID student, UUID year, String ifMatch, AcademicStatus required) {
        if (ifMatch == null || ifMatch.isBlank()) {
            throw new ApiFailure(HttpStatus.PRECONDITION_REQUIRED, "PRECONDITION_REQUIRED", "Rechargez la version du rattachement.");
        }
        AcademicRecord current = record(student, year);
        if (!etag(current).equals(ifMatch.trim())) {
            throw stale();
        }
        if (current.status() != required) {
            throw ApiFailure.conflict("INVALID_TRANSITION", "Cette action ne correspond plus à l’état du rattachement.");
        }
        return current;
    }

    private AcademicRecord update(UUID student, AcademicRecord old, UUID offering, AcademicStatus status, String action,
                                  String reason, Jwt token) {
        requireActiveOffering(offering, old.academicYearId());
        if (!repository.updateRecord(old.id(), old.version(), offering, status)) {
            throw stale();
        }
        repository.audit(student, actor(token), "ACADEMIC_RECORD", old.id(), action,
                Map.of("before", Map.of("offeringId", old.offeringId(), "status", old.status()),
                        "after", Map.of("offeringId", offering, "status", status)), reason);
        return record(student, old.academicYearId());
    }

    private void requireActiveOffering(UUID offering, UUID year) {
        if (repository.findOffering(offering, true).filter(row -> row.active() && row.academicYearId().equals(year)).isEmpty()) {
            throw new ApiFailure(HttpStatus.UNPROCESSABLE_ENTITY, "OFFERING_UNAVAILABLE",
                    "Cette offre est indisponible pour l’année choisie.");
        }
    }

    private static void verifyMatricule(Student student, Object matricule) {
        if (!student.matricule().equals(matricule)) {
            throw identityConflict();
        }
    }

    static UUID actor(Jwt token) {
        return UUID.fromString(token.getSubject());
    }

    static String etag(AcademicRecord record) {
        return "\"v" + record.version() + "\"";
    }

    private static ApiFailure identityConflict() {
        return ApiFailure.conflict("IDENTITY_CONFLICT", "Le compte et le matricule ne correspondent pas. Contactez la scolarité.");
    }

    private static ApiFailure stale() {
        return new ApiFailure(HttpStatus.PRECONDITION_FAILED, "VERSION_CONFLICT",
                "Le dossier a été modifié. Rechargez-le avant de confirmer votre choix.");
    }
}
