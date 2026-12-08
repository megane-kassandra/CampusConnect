package com.campusconnect.student;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.LocalDate;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/internal/students/v1")
class EnrollmentContextController {
    private static final String TOKEN = "X-Enrollment-Service-Token";
    private final StudentRepository students;
    private final byte[] enrollmentToken;

    EnrollmentContextController(StudentRepository students,
                                @Value("${ENROLLMENT_INTERNAL_TOKEN:}") String enrollmentToken) {
        this.students = students;
        this.enrollmentToken = enrollmentToken.getBytes(StandardCharsets.UTF_8);
    }

    @GetMapping("/records/{studentId}")
    Identity byStudent(@PathVariable UUID studentId, @RequestHeader(value = TOKEN, required = false) String token) {
        authorize(token);
        return Identity.from(students.byId(studentId));
    }

    @GetMapping("/records/{studentId}/academic-records/{yearId}/registration-context")
    Context record(@PathVariable UUID studentId, @PathVariable UUID yearId,
                   @RequestHeader(value = TOKEN, required = false) String token) {
        authorize(token);
        var student = students.byId(studentId);
        var record = students.record(studentId, yearId);
        return new Context(studentId, student.authUserId(), yearId, record.offeringId(), record.status(), record.version());
    }

    @GetMapping("/offerings/{offeringId}")
    Offer offer(@PathVariable UUID offeringId, @RequestHeader(value = TOKEN, required = false) String token) {
        authorize(token);
        var offer = students.findOffering(offeringId, false)
                .orElseThrow(() -> ApiFailure.missing("OFFERING_NOT_FOUND", "Offre introuvable."));
        var year = students.findYear(offer.academicYearId());
        return new Offer(offer.id(), year.id(), year.code(), year.startsOn(), offer.facultyCode(),
                offer.facultyLabel(), offer.programCode(), offer.programLabel(), offer.levelCode(), offer.levelLabel(), offer.active());
    }

    private void authorize(String token) {
        if (enrollmentToken.length < 32 || token == null
                || !MessageDigest.isEqual(enrollmentToken, token.getBytes(StandardCharsets.UTF_8))) {
            throw new ApiFailure(HttpStatus.UNAUTHORIZED, "UNAUTHORIZED", "Identité de service requise.");
        }
    }

    record Identity(UUID studentId, UUID authUserId, String firstName, String lastName, String matricule) {
        static Identity from(Models.Student s) {
            return new Identity(s.id(), s.authUserId(), s.firstName(), s.lastName(), s.matricule());
        }
    }
    record Context(UUID studentId, UUID authUserId, UUID yearId, UUID offeringId,
                   Models.AcademicStatus status, int recordVersion) {}
    record Offer(UUID offeringId, UUID yearId, String yearCode, LocalDate startsOn, String facultyCode, String facultyLabel,
                 String programCode, String programLabel, String levelCode, String levelLabel, boolean active) {}
}
