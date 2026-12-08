package com.campusconnect.enrollment;

import static com.campusconnect.enrollment.Domain.*;
import java.net.URI;
import java.net.http.HttpClient;
import java.time.Duration;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;

@Component
class StudentClient {
    private final RestClient client;
    private final String token;

    StudentClient(@Value("${enrollment.student-url}") URI url, @Value("${enrollment.internal-token}") String token) {
        if (token.getBytes(java.nio.charset.StandardCharsets.UTF_8).length < 32)
            throw new IllegalArgumentException("ENROLLMENT_INTERNAL_TOKEN doit contenir au moins 32 octets.");
        var factory = new JdkClientHttpRequestFactory(HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2)).build());
        factory.setReadTimeout(Duration.ofSeconds(3));
        this.client = RestClient.builder().baseUrl(url.toString() + "/internal/students/v1")
                .requestFactory(factory).build();
        this.token = token;
    }

    Offer offer(UUID id) {
        Offer offering = get("/offerings/{id}", Offer.class, id);
        if (!id.equals(offering.offeringId()) || offering.yearId() == null || offering.startsOn() == null) throw unavailable();
        return offering;
    }
    Identity identity(UUID id) {
        Identity identity = get("/records/{id}", Identity.class, id);
        if (!id.equals(identity.studentId()) || identity.authUserId() == null) throw unavailable();
        return identity;
    }
    StudentContext context(UUID student, UUID year) {
        return get("/records/{id}/academic-records/{year}/registration-context", StudentContext.class, student, year);
    }

    private <T> T get(String path, Class<T> type, Object... args) {
        try {
            T result = client.get().uri(path, args).header("X-Enrollment-Service-Token", token)
                    .header("X-Request-ID", RequestContext.id()).retrieve().body(type);
            if (result == null) throw unavailable();
            return result;
        } catch (RestClientResponseException e) {
            if (e.getStatusCode().value() == 404)
                throw rule("REQUIREMENT_MISSING", "La fiche, l’offre ou le rattachement est introuvable dans Student.");
            throw unavailable();
        } catch (RestClientException e) {
            throw unavailable();
        }
    }

    private static ApiFailure unavailable() {
        return error(503, "STUDENT_UNAVAILABLE", "Student est temporairement indisponible. Réessayez.");
    }
}
