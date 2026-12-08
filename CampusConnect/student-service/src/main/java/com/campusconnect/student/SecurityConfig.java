package com.campusconnect.student;

import jakarta.servlet.DispatcherType;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import javax.crypto.spec.SecretKeySpec;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.MediaType;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.oauth2.core.DelegatingOAuth2TokenValidator;
import org.springframework.security.oauth2.core.OAuth2Error;
import org.springframework.security.oauth2.core.OAuth2TokenValidatorResult;
import org.springframework.security.oauth2.jose.jws.MacAlgorithm;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.JwtValidators;
import org.springframework.security.oauth2.jwt.NimbusJwtDecoder;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.security.web.AuthenticationEntryPoint;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.context.SecurityContextHolderFilter;
import org.springframework.boot.web.servlet.FilterRegistrationBean;
import tools.jackson.databind.json.JsonMapper;

@Configuration
class SecurityConfig {
    private static final String PREFIX = "/api/students/v1";
    private static final Set<String> ROLES = Set.of("STUDENT", "ADMIN", "LECTURER");

    @Bean
    FilterRegistrationBean<RequestContext> requestContextRegistration(RequestContext filter) {
        FilterRegistrationBean<RequestContext> registration = new FilterRegistrationBean<>(filter);
        registration.setEnabled(false);
        return registration;
    }

    @Bean
    SecurityFilterChain apiSecurity(HttpSecurity http, RequestContext requestContext, JsonMapper json) throws Exception {
        AuthenticationEntryPoint unauthorized = (request, response, error) -> {
            response.setStatus(401);
            response.setHeader("WWW-Authenticate", "Bearer");
            response.setContentType(MediaType.APPLICATION_JSON_VALUE);
            json.writeValue(response.getOutputStream(), ApiError.of("UNAUTHORIZED", "Reconnectez-vous pour continuer."));
        };
        return http
                .addFilterBefore(requestContext, SecurityContextHolderFilter.class)
                .csrf(csrf -> csrf.disable())
                .sessionManagement(session -> session.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
                .authorizeHttpRequests(auth -> auth
                        .dispatcherTypeMatchers(DispatcherType.ERROR).permitAll()
                        .requestMatchers("/actuator/health", "/actuator/health/**").permitAll()
                        .requestMatchers(org.springframework.http.HttpMethod.GET, "/internal/students/v1/records/{studentId}",
                                "/internal/students/v1/offerings/{offeringId}",
                                "/internal/students/v1/records/{studentId}/academic-records/{yearId}/registration-context").permitAll()
                        .requestMatchers(PREFIX + "/me", PREFIX + "/me/identity-sync").hasRole("STUDENT")
                        .requestMatchers(PREFIX + "/**", "/actuator/prometheus").hasRole("ADMIN")
                        .anyRequest().denyAll())
                .exceptionHandling(errors -> errors
                        .authenticationEntryPoint(unauthorized)
                        .accessDeniedHandler((req, res, ex) -> {
                            res.setStatus(403);
                            res.setContentType(MediaType.APPLICATION_JSON_VALUE);
                            json.writeValue(res.getOutputStream(), ApiError.of("FORBIDDEN", "Vous ne disposez pas de cet accès."));
                        }))
                .oauth2ResourceServer(resource -> resource.authenticationEntryPoint(unauthorized)
                        .jwt(jwt -> jwt.jwtAuthenticationConverter(token ->
                        new JwtAuthenticationToken(token, List.of(new SimpleGrantedAuthority("ROLE_" + token.getClaimAsString("role")))))))
                .build();
    }

    @Bean
    JwtDecoder jwtDecoder(@Value("${student.jwt-secret}") String secret) {
        byte[] key = secret.getBytes(StandardCharsets.UTF_8);
        if (key.length < 32) {
            throw new IllegalArgumentException("La clé JWT doit contenir au moins 32 octets.");
        }
        NimbusJwtDecoder decoder = NimbusJwtDecoder.withSecretKey(new SecretKeySpec(key, "HmacSHA256"))
                .macAlgorithm(MacAlgorithm.HS256).build();
        decoder.setJwtValidator(new DelegatingOAuth2TokenValidator<>(
                JwtValidators.createDefaultWithIssuer("campusconnect-auth"), SecurityConfig::validateAccessClaims));
        return decoder;
    }

    private static OAuth2TokenValidatorResult validateAccessClaims(Jwt jwt) {
        Object role = jwt.getClaims().get("role");
        String subject = jwt.getSubject();
        Instant issued = jwt.getIssuedAt();
        boolean valid = subject != null && subject.matches("[0-9a-fA-F-]{36}")
                && issued != null && jwt.getExpiresAt() != null
                && issued.isBefore(jwt.getExpiresAt()) && !issued.isAfter(Instant.now().plusSeconds(30))
                && jwt.getExpiresAt().isAfter(Instant.now())
                && role instanceof String value && ROLES.contains(value)
                && !jwt.hasClaim("scope") && !jwt.hasClaim("aud");
        if (valid) {
            try {
                UUID.fromString(subject);
                return OAuth2TokenValidatorResult.success();
            } catch (IllegalArgumentException ignored) {
                // Refuser les sujets non conformes au contrat Auth.
            }
        }
        return OAuth2TokenValidatorResult.failure(new OAuth2Error("invalid_token", "Jeton d’accès invalide.", null));
    }
}
