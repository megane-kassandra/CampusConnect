package com.campusconnect.student;

import static com.campusconnect.student.Models.*;
import static com.campusconnect.student.StudentService.etag;

import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.Size;
import java.util.List;
import java.util.UUID;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/students/v1")
class StudentController {
    private static final String ANNUAL = "/records/{id}/academic-records";
    private final StudentService students;
    private final AcademicCatalog catalog;

    StudentController(StudentService students, AcademicCatalog catalog) {
        this.students = students;
        this.catalog = catalog;
    }

    @GetMapping("/me")
    MyRecord me(@AuthenticationPrincipal Jwt jwt) {
        return students.mine(jwt);
    }

    @PutMapping("/me")
    ResponseEntity<MyRecord> provision(@AuthenticationPrincipal Jwt jwt) {
        Provisioned result = students.provision(jwt);
        return ResponseEntity.status(result.created() ? HttpStatus.CREATED : HttpStatus.OK).body(result.record());
    }

    @PostMapping("/me/identity-sync")
    MyRecord syncIdentity(@AuthenticationPrincipal Jwt jwt) {
        return students.syncIdentity(jwt);
    }

    @GetMapping("/records")
    Page<StudentSummary> list(@RequestParam(defaultValue = "") @Size(max = 100) String q,
                              @RequestParam(required = false) UUID academicYearId,
                              @RequestParam(required = false) UUID offeringId,
                              @RequestParam(required = false) AcademicStatus academicStatus,
                              @RequestParam(defaultValue = "0") @Min(0) int page,
                              @RequestParam(defaultValue = "20") @Min(1) @Max(100) int size) {
        return students.students(q, academicYearId, offeringId, academicStatus, page, size);
    }

    @GetMapping("/records/{id}")
    AdminRecord admin(@PathVariable UUID id) {
        return students.adminRecord(id);
    }

    @GetMapping(ANNUAL + "/{yearId}")
    ResponseEntity<AcademicRecord> annual(@PathVariable UUID id, @PathVariable UUID yearId) {
        return versioned(HttpStatus.OK, students.record(id, yearId));
    }

    @PostMapping(ANNUAL)
    ResponseEntity<AcademicRecord> prepare(@PathVariable UUID id, @Valid @RequestBody NewRecord input,
                                           @AuthenticationPrincipal Jwt jwt) {
        return versioned(HttpStatus.CREATED, students.prepare(id, input, jwt));
    }

    @PatchMapping(ANNUAL + "/{yearId}")
    ResponseEntity<AcademicRecord> change(@PathVariable UUID id, @PathVariable UUID yearId,
                                          @RequestHeader(value = HttpHeaders.IF_MATCH, required = false) String match,
                                          @Valid @RequestBody ChangeOffering input, @AuthenticationPrincipal Jwt jwt) {
        return versioned(HttpStatus.OK, students.changeDraft(id, yearId, input.offeringId(), match, jwt));
    }

    @PostMapping(ANNUAL + "/{yearId}/validate")
    ResponseEntity<AcademicRecord> validate(@PathVariable UUID id, @PathVariable UUID yearId,
                                            @RequestHeader(value = HttpHeaders.IF_MATCH, required = false) String match,
                                            @AuthenticationPrincipal Jwt jwt) {
        return versioned(HttpStatus.OK, students.validate(id, yearId, match, jwt));
    }

    @PostMapping(ANNUAL + "/{yearId}/corrections")
    ResponseEntity<AcademicRecord> correct(@PathVariable UUID id, @PathVariable UUID yearId,
                                           @RequestHeader(value = HttpHeaders.IF_MATCH, required = false) String match,
                                           @Valid @RequestBody Correction input, @AuthenticationPrincipal Jwt jwt) {
        return versioned(HttpStatus.OK, students.correct(id, yearId, input, match, jwt));
    }

    @GetMapping("/records/{id}/audit")
    Page<AuditEvent> audit(@PathVariable UUID id, @RequestParam(defaultValue = "0") @Min(0) int page,
                           @RequestParam(defaultValue = "20") @Min(1) @Max(100) int size) {
        return students.audit(id, page, size);
    }

    @GetMapping("/academic-years")
    List<Year> years() {
        return catalog.years();
    }

    @PostMapping("/academic-years")
    ResponseEntity<Year> createYear(@Valid @RequestBody NewYear input, @AuthenticationPrincipal Jwt jwt) {
        return ResponseEntity.status(HttpStatus.CREATED).body(catalog.createYear(input, jwt));
    }

    @PutMapping("/academic-years/current")
    Year setCurrent(@Valid @RequestBody SetCurrentYear input, @AuthenticationPrincipal Jwt jwt) {
        return catalog.setCurrent(input.academicYearId(), jwt);
    }

    @GetMapping("/academic-years/{yearId}/offerings")
    List<Offering> offerings(@PathVariable UUID yearId) {
        return catalog.offerings(yearId);
    }

    @PostMapping("/academic-years/{yearId}/offerings")
    ResponseEntity<Offering> createOffering(@PathVariable UUID yearId, @Valid @RequestBody NewOffering input,
                                            @AuthenticationPrincipal Jwt jwt) {
        return ResponseEntity.status(HttpStatus.CREATED).body(catalog.createOffering(yearId, input, jwt));
    }

    @PatchMapping("/offerings/{offeringId}")
    Offering offeringAvailability(@PathVariable UUID offeringId, @Valid @RequestBody OfferingAvailability input,
                                   @AuthenticationPrincipal Jwt jwt) {
        return catalog.changeAvailability(offeringId, input.active(), jwt);
    }

    private static ResponseEntity<AcademicRecord> versioned(HttpStatus status, AcademicRecord record) {
        return ResponseEntity.status(status).eTag(etag(record)).body(record);
    }
}
