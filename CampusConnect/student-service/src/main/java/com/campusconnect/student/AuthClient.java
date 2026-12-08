package com.campusconnect.student;

import java.net.URI;
import java.net.http.HttpClient;
import java.time.Duration;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.http.client.JdkClientHttpRequestFactory;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestClientResponseException;

@Component
class AuthClient {
    private final RestClient client;

    AuthClient(@Value("${student.auth-base-url}") URI baseUrl) {
        var requestFactory = new JdkClientHttpRequestFactory(
                HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2)).build());
        requestFactory.setReadTimeout(Duration.ofSeconds(3));
        client = RestClient.builder().baseUrl(baseUrl.toString()).requestFactory(requestFactory).build();
    }

    Models.Identity studentIdentity(Jwt token) {
        Models.Identity identity;
        try {
            identity = client.get().uri("/api/auth/me")
                    .headers(headers -> headers.setBearerAuth(token.getTokenValue()))
                    .header("X-Request-ID", RequestContext.id())
                    .retrieve().body(Models.Identity.class);
        } catch (RestClientResponseException error) {
            if (error.getStatusCode().value() == 401 || error.getStatusCode().value() == 403) {
                throw new ApiFailure(HttpStatus.FORBIDDEN, "FORBIDDEN", "Le compte étudiant doit être actif.");
            }
            throw unavailable();
        } catch (RestClientException error) {
            throw unavailable();
        }
        if (identity == null) {
            throw unavailable();
        }
        if (!"STUDENT".equals(identity.role()) || !"ACTIVE".equals(identity.status())) {
            throw new ApiFailure(HttpStatus.FORBIDDEN, "FORBIDDEN", "Le compte étudiant doit être actif.");
        }
        if (!UUID.fromString(token.getSubject()).equals(identity.id())
                || identity.matricule() == null || !identity.matricule().matches("[A-Z0-9]{1,32}")
                || !identity.matricule().equals(token.getClaims().get("matricule"))) {
            throw ApiFailure.conflict("IDENTITY_CONFLICT", "Le compte et le matricule ne correspondent pas.");
        }
        if (!validName(identity.firstName()) || !validName(identity.lastName())) {
            throw unavailable();
        }
        return identity;
    }

    private static boolean validName(String name) {
        return name != null && !name.isBlank() && name.length() <= 100;
    }

    private static ApiFailure unavailable() {
        return new ApiFailure(HttpStatus.SERVICE_UNAVAILABLE, "AUTH_UNAVAILABLE",
                "Le service d’authentification est temporairement indisponible. Réessayez.");
    }
}
