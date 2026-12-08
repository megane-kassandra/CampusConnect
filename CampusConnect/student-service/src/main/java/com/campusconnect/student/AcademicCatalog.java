package com.campusconnect.student;

import static com.campusconnect.student.Models.*;
import static com.campusconnect.student.StudentService.actor;

import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
class AcademicCatalog {
    private final StudentRepository repository;

    AcademicCatalog(StudentRepository repository) {
        this.repository = repository;
    }

    List<Year> years() {
        return repository.years();
    }

    @Transactional
    public Year createYear(NewYear input, Jwt token) {
        int start = Integer.parseInt(input.code().substring(0, 4));
        int end = Integer.parseInt(input.code().substring(5, 9));
        if (end != start + 1 || start == 0 || !input.endsOn().isAfter(input.startsOn())) {
            throw ApiFailure.invalid("Utilisez deux années consécutives et une date de fin postérieure au début.");
        }
        UUID id = UUID.randomUUID();
        if (!repository.insertYear(id, input)) {
            throw ApiFailure.conflict("YEAR_EXISTS", "Cette année académique existe déjà.");
        }
        repository.audit(null, actor(token), "ACADEMIC_YEAR", id, "YEAR_CREATED", Map.of("code", input.code()), null);
        return repository.findYear(id);
    }

    @Transactional
    public Year setCurrent(UUID id, Jwt token) {
        repository.lockYearSelection();
        Year target = repository.findYear(id);
        if (target.current()) {
            return target;
        }
        String previous = repository.currentYear().map(Year::code).orElse("");
        repository.setCurrentYear(id);
        repository.audit(null, actor(token), "ACADEMIC_YEAR", id, "CURRENT_YEAR_CHANGED",
                Map.of("before", previous, "after", target.code()), null);
        return repository.findYear(id);
    }

    List<Offering> offerings(UUID year) {
        repository.findYear(year);
        return repository.offerings(year);
    }

    @Transactional
    public Offering createOffering(UUID year, NewOffering input, Jwt token) {
        repository.findYear(year);
        UUID id = UUID.randomUUID();
        if (!repository.insertOffering(id, year, input)) {
            throw ApiFailure.conflict("OFFERING_EXISTS", "Cette offre existe déjà pour cette année.");
        }
        repository.audit(null, actor(token), "OFFERING", id, "OFFERING_CREATED", Map.of("academicYearId", year), null);
        return offering(id, false);
    }

    @Transactional
    public Offering changeAvailability(UUID id, boolean active, Jwt token) {
        Offering previous = offering(id, true);
        if (previous.active() != active) {
            repository.setOfferingAvailability(id, active);
            repository.audit(null, actor(token), "OFFERING", id, "OFFERING_AVAILABILITY_CHANGED",
                    Map.of("before", previous.active(), "after", active), null);
        }
        return offering(id, false);
    }

    private Offering offering(UUID id, boolean lock) {
        return repository.findOffering(id, lock).orElseThrow(
                () -> ApiFailure.missing("OFFERING_NOT_FOUND", "Offre académique introuvable."));
    }
}
