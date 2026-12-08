package com.campusconnect.student;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.UUID;
import tools.jackson.databind.JsonNode;

final class Models {
    private Models() {}

    record Identity(UUID id, String firstName, String lastName, String role, String status, String matricule) {}
    record Student(UUID id, UUID authUserId, String matricule, String firstName, String lastName) {}
    record Year(UUID id, String code, LocalDate startsOn, LocalDate endsOn, boolean current) {}
    record Offering(UUID id, UUID academicYearId, String facultyCode, String facultyLabel, String programCode,
                    String programLabel, String levelCode, String levelLabel, boolean active) {}
    enum AcademicStatus { DRAFT, VALIDATED }
    enum RecordState { NO_CURRENT_YEAR, AWAITING_ASSIGNMENT, READY }

    record AcademicRecord(UUID id, UUID academicYearId, String academicYear, UUID offeringId,
                          String faculty, String program, String level, AcademicStatus status, int version,
                          OffsetDateTime validatedAt, OffsetDateTime updatedAt) {}
    record PublishedRecord(String academicYear, String faculty, String program, String level, AcademicStatus status) {
        static PublishedRecord from(AcademicRecord record) {
            return new PublishedRecord(record.academicYear(), record.faculty(), record.program(), record.level(), record.status());
        }
    }
    record MyRecord(UUID id, String matricule, String firstName, String lastName, Year currentAcademicYear,
                    RecordState recordState, PublishedRecord currentRecord, List<PublishedRecord> history) {}
    record Provisioned(MyRecord record, boolean created) {}
    record AdminRecord(UUID id, String matricule, String firstName, String lastName, List<AcademicRecord> academicRecords) {}
    record StudentSummary(UUID id, String matricule, String firstName, String lastName, RecordState currentRecordState,
                          AcademicStatus matchedAcademicStatus) {}
    record AuditEvent(UUID id, UUID actorAuthUserId, String targetType, UUID targetId, String action, JsonNode changes,
                      String reason, String requestId, OffsetDateTime occurredAt) {}
    record Page<T>(List<T> items, int page, int size, long totalItems) {}

    record NewYear(@NotBlank @Pattern(regexp = "[0-9]{4}-[0-9]{4}") String code,
                   @NotNull LocalDate startsOn, @NotNull LocalDate endsOn) {}
    record SetCurrentYear(@NotNull UUID academicYearId) {}
    record NewOffering(@NotBlank @Pattern(regexp = "[a-zA-Z0-9_-]{1,32}") String facultyCode,
                       @NotBlank @Size(max = 120) String facultyLabel,
                       @NotBlank @Pattern(regexp = "[a-zA-Z0-9_-]{1,32}") String programCode,
                       @NotBlank @Size(max = 120) String programLabel,
                       @NotBlank @Pattern(regexp = "[a-zA-Z0-9_-]{1,32}") String levelCode,
                       @NotBlank @Size(max = 120) String levelLabel, Boolean active) {}
    record OfferingAvailability(@NotNull Boolean active) {}
    record NewRecord(@NotNull UUID academicYearId, @NotNull UUID offeringId) {}
    record ChangeOffering(@NotNull UUID offeringId) {}
    record Correction(@NotNull UUID offeringId, @NotBlank @Size(min = 5, max = 500) String reason) {}
}
