package com.campusconnect.enrollment;

import java.time.Instant;
import java.time.LocalDate;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.security.oauth2.jwt.Jwt;

final class Domain {
    private Domain() {}

    enum CampaignState { BROUILLON, PUBLIEE, FERMEE }
    enum ApplicationState { BROUILLON, SOUMIS, EN_INSTRUCTION, A_CORRIGER, APPROUVE, REFUSE, FINALISE, RETIRE }
    enum ApplicationType { FIRST_ADMISSION, REENROLLMENT }
    enum Decision { REQUEST_CHANGES, APPROVE, REJECT }
    enum CheckState { PENDING, VERIFIED, REJECTED }
    enum Category { REQUIRED, OPTIONAL, RETAKE }

    record Actor(UUID id, boolean admin) {
        static Actor from(Jwt jwt) {
            return new Actor(UUID.fromString(jwt.getSubject()), "ADMIN".equals(jwt.getClaimAsString("role")));
        }
        void requireAdmin() {
            if (!admin) throw error(403, "FORBIDDEN", "Action réservée à la scolarité.");
        }
        void requireOwner(UUID owner) {
            if (!admin && !id.equals(owner)) throw missing();
        }
    }

    record Offer(UUID offeringId, UUID yearId, String yearCode, LocalDate startsOn, String facultyCode, String facultyLabel,
                 String programCode, String programLabel, String levelCode, String levelLabel, boolean active) {
        String programKey() { return facultyCode + ":" + programCode; }
    }
    record Identity(UUID studentId, UUID authUserId, String firstName, String lastName, String matricule) {}
    record StudentContext(UUID studentId, UUID authUserId, UUID yearId, UUID offeringId, String status, int recordVersion) {}

    record Policy(List<String> requiredFields, List<String> documentTypes, List<String> requiredDocuments,
                  List<String> requiredChecks, boolean allowLateCorrections) {}
    record Settings(String communique, String description, Long feesXaf, List<ApplicationType> types) {}
    record NewCampaign(String code, UUID yearId, UUID offeringId, Instant opensAt, Instant closesAt,
                       Settings settings, Policy policy) {}
    record CampaignChange(Instant opensAt, Instant closesAt, Settings settings, Policy policy, String reason, String reference) {}
    record Reason(String reason, String reference) {}
    record Campaign(UUID id, String code, CampaignState status, Instant opensAt, Instant closesAt,
                    int version, int policyVersion, Offer offer, Settings settings, Policy policy) {
        boolean open(Instant instant) {
            return status == CampaignState.PUBLIEE && !instant.isBefore(opensAt) && instant.isBefore(closesAt);
        }
    }

    record Applicant(String firstName, String lastName, String email) {}
    record NewApplication(UUID campaignId, ApplicationType type, Applicant applicant, Map<String, String> fields) {}
    record ApplicationSummary(UUID id, String reference, UUID campaignId, ApplicationType type, ApplicationState status, int version, Instant createdAt, String applicantName) {}
    record CreatedApplication(UUID id, String reference, ApplicationState status, int version) {}
    record ApplicationPatch(Map<String, String> fields) {}
    record DecisionInput(Decision decision, String reason, String reference, List<String> targets, Instant deadline,
                         List<String> retakeSubjectIds) {}
    record LinkInput(UUID studentId) {}
    record CheckInput(CheckState status, String reference, LocalDate verifiedOn, String reason) {}
    record Correction(List<String> targets, Instant deadline, String reason, String reference,
                      int previousVersion, Map<String, UUID> previousDocuments, Map<String, String> previousFields) {}
    record ApplicationData(Applicant applicant, Map<String, String> fields, Correction correction, List<String> retakeSubjectIds) {}
    record Application(UUID id, String reference, UUID campaignId, ApplicationType type, ApplicationState status,
                       UUID ownerId, UUID studentId, int policyVersion, int version, Instant submittedAt,
                       Instant createdAt, ApplicationData data) {}
    record Piece(UUID id, String type, int version, String mediaType, String originalName, String state, Instant uploadedAt) {}
    record FileContent(String mediaType, String originalName, byte[] bytes) {}
    record Control(String type, CheckState status, String reference, LocalDate verifiedOn, String reason) {}
    record Revision(int version, Instant submittedAt, tools.jackson.databind.JsonNode snapshot) {}
    record Event(String action, Instant occurredAt, tools.jackson.databind.JsonNode details, UUID actorId, String requestId) {}
    record StatusEvent(String action, Instant occurredAt, String author, String reason, String reference) {}
    record ApplicationView(UUID id, String reference, UUID campaignId, ApplicationType type, ApplicationState status,
                           UUID studentId, UUID ownerId, int version, int policyVersion, Instant submittedAt, Instant createdAt,
                           String nextAction, UUID enrollmentId, Campaign campaign, Policy policy, Applicant applicant,
                           Map<String, String> fields, CorrectionView correction, List<Piece> documents, List<Control> checks,
                           List<StatusEvent> history) {}
    record CorrectionView(List<String> targets, Instant deadline, String reason, String reference) {}

    record Enrollment(UUID id, String reference, UUID applicationId, UUID studentId, UUID ownerId, Offer offer,
                      String status, int studentVersion, Instant finalizedAt, Identity holder) {}
    record Finalized(UUID enrollmentId, String reference) {}
    record Subject(String id, String title, int credits, Category category, List<String> excludes) {}
    record Term(String termId, int minimumCredits, int maximumCredits, List<Subject> subjects) {}
    record CatalogInput(List<Term> terms) {}
    record Catalog(int version, List<Term> terms) {}
    record SelectionInput(List<String> subjectIds, int catalogVersion) {}
    record Selection(UUID enrollmentId, String termId, int catalogVersion, int version, String state,
                     List<String> subjectIds, List<Subject> subjects) {}
    record EnrollmentView(UUID id, String reference, UUID applicationId, UUID studentId, Offer offer, String status,
                          int studentVersion, Instant finalizedAt, List<Selection> selections, Catalog catalog,
                          List<String> retakeSubjectIds) {}
    record Page<T>(List<T> items, int page, int size, long totalItems) {}
    record Mutation<T>(T body, int httpStatus, int version, String location) {}
    record Replay(String fingerprint, UUID resourceId, tools.jackson.databind.JsonNode response) {}

    static ApiFailure error(int status, String code, String message) {
        return new ApiFailure(HttpStatus.valueOf(status), code, message);
    }
    static ApiFailure missing() { return error(404, "NOT_FOUND", "Ressource introuvable."); }
    static ApiFailure conflict(String code, String message) { return error(409, code, message); }
    static ApiFailure rule(String code, String message) { return error(422, code, message); }
    static String etag(int version) { return "\"v" + version + "\""; }
    static void match(String header, int version) {
        if (header == null || header.isBlank()) throw error(428, "PRECONDITION_REQUIRED", "Fournissez l’ETag courant.");
        if (!etag(version).equals(header.trim())) throw error(412, "VERSION_CONFLICT", "Une nouvelle version est disponible. Rechargez le dossier.");
    }
    static String bounded(String raw, int min, int max, String field) {
        String value = raw == null ? "" : raw.strip();
        if (value.length() < min || value.length() > max)
            throw ApiFailure.invalid("Champ invalide : " + field + ".");
        return value;
    }
    static String code(String value) {
        if (value == null || !value.matches("[A-Z0-9][A-Z0-9_-]{0,39}")) throw ApiFailure.invalid("Code invalide.");
        return value;
    }
    static <T> List<T> unique(List<T> values, int max, String label) {
        if (values == null || values.size() > max || values.stream().anyMatch(java.util.Objects::isNull)
                || new java.util.HashSet<>(values).size() != values.size()) throw ApiFailure.invalid("Liste invalide : " + label + ".");
        return List.copyOf(values);
    }
}
