package com.campusconnect.student;

import static org.assertj.core.api.Assertions.assertThat;

import com.nimbusds.jose.JOSEObjectType;
import com.nimbusds.jose.JWSAlgorithm;
import com.nimbusds.jose.JWSHeader;
import com.nimbusds.jose.crypto.MACSigner;
import com.nimbusds.jwt.JWTClaimsSet;
import com.nimbusds.jwt.SignedJWT;
import com.sun.net.httpserver.HttpServer;
import io.zonky.test.db.postgres.embedded.EmbeddedPostgres;
import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Date;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class StudentServiceIntegrationTest {
    private static final String SECRET = "student-service-local-test-key-123456789-test-only";
    private static final String ENROLLMENT_TOKEN = "enrollment-service-internal-test-token-123456";
    private static final UUID STUDENT = UUID.randomUUID();
    private static final UUID ADMIN = UUID.randomUUID();
    private static final String MATRICULE = "CC202600042";
    private static final AtomicBoolean AUTH_AVAILABLE = new AtomicBoolean(true);
    private static final AtomicReference<String> FIRST_NAME = new AtomicReference<>("Amina");
    private static final JsonMapper JSON = JsonMapper.builder().build();
    private static final HttpClient HTTP = HttpClient.newHttpClient();

    private static EmbeddedPostgres postgres;
    private static HttpServer auth;

    @Autowired
    JdbcClient database;

    @LocalServerPort
    int port;

    @DynamicPropertySource
    static void properties(DynamicPropertyRegistry registry) throws Exception {
        postgres = EmbeddedPostgres.builder().setServerConfig("unix_socket_directories", "").start();
        auth = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        auth.createContext("/api/auth/me", exchange -> {
            boolean available = AUTH_AVAILABLE.get();
            byte[] body = JSON.writeValueAsBytes(Map.of("id", STUDENT, "firstName", FIRST_NAME.get(),
                    "lastName", "Diallo", "status", "ACTIVE", "role", "STUDENT", "matricule", MATRICULE));
            exchange.getResponseHeaders().set("Content-Type", "application/json");
            exchange.sendResponseHeaders(available ? 200 : 503, body.length);
            try (var stream = exchange.getResponseBody()) {
                stream.write(body);
            }
        });
        auth.start();
        registry.add("spring.datasource.url", () -> postgres.getJdbcUrl("postgres", "postgres"));
        registry.add("spring.datasource.username", () -> "postgres");
        registry.add("spring.datasource.password", () -> "");
        registry.add("student.jwt-secret", () -> SECRET);
        registry.add("ENROLLMENT_INTERNAL_TOKEN", () -> ENROLLMENT_TOKEN);
        registry.add("student.auth-base-url", () -> "http://127.0.0.1:" + auth.getAddress().getPort());
    }

    @AfterAll
    static void stopDependencies() throws Exception {
        if (auth != null) {
            auth.stop(0);
        }
        if (postgres != null) {
            postgres.close();
        }
    }

    @Test
    void lifecyclePermissionsConcurrencyAndHistory() throws Exception {
        String student = jwt(STUDENT, "STUDENT", MATRICULE, false, false);
        String admin = jwt(ADMIN, "ADMIN", null, false, false);
        String lecturer = jwt(UUID.randomUUID(), "LECTURER", null, false, false);
        expect("GET", "/me", null, null, null, 401);
        expect("GET", "/me", jwt(STUDENT, "STUDENT", MATRICULE, true, false), null, null, 401);
        expect("GET", "/me", jwt(STUDENT, "STUDENT", MATRICULE, false, true), null, null, 401);
        expect("GET", "/records", lecturer, null, null, 403);
        expect("GET", "/records", student, null, null, 403);
        expect("GET", "/me", student, null, null, 404);

        AUTH_AVAILABLE.set(false);
        expect("PUT", "/me", student, null, null, 503);
        AUTH_AVAILABLE.set(true);
        var first = HTTP.sendAsync(request("PUT", "/me", student, null, null), HttpResponse.BodyHandlers.ofString());
        var second = HTTP.sendAsync(request("PUT", "/me", student, null, null), HttpResponse.BodyHandlers.ofString());
        var a = first.get(10, TimeUnit.SECONDS);
        var b = second.get(10, TimeUnit.SECONDS);
        assertThat(java.util.List.of(a.statusCode(), b.statusCode())).containsExactlyInAnyOrder(201, 200);
        String id = data(a).required("id").asString();
        assertThat(data(b).required("id").asString()).isEqualTo(id);
        AUTH_AVAILABLE.set(false);
        expect("GET", "/me", student, null, null, 200);
        expect("PUT", "/me", student, null, null, 200);
        AUTH_AVAILABLE.set(true);
        FIRST_NAME.set("Aminata");
        assertThat(data(expect("POST", "/me/identity-sync", student, null, null, 200)).required("firstName").asString())
                .isEqualTo("Aminata");
        assertThat(data(expect("GET", "/records?q=CC2026", admin, null, null, 200)).required("totalItems").asInt())
                .isEqualTo(1);

        expect("POST", "/academic-years", admin, Map.of("code", "pas-une-année"), null, 400);
        expect("POST", "/academic-years", admin,
                Map.of("code", "2026-2028", "startsOn", "2026-09-01", "endsOn", "2028-07-01"), null, 400);
        expect("GET", "/records/" + id, admin, null, null, 200);
        expect("GET", "/records/" + UUID.randomUUID(), admin, null, null, 404);
        expect("GET", "/records/invalide", admin, null, null, 400);
        expect("GET", "/me", jwt(STUDENT, "STUDENT", "CC202600043", false, false), null, null, 409);

        String year = createYear(admin, "2026-2027");
        expect("POST", "/academic-years", admin,
                Map.of("code", "2026-2027", "startsOn", "2026-09-01", "endsOn", "2027-06-30"), null, 409);
        String next = createYear(admin, "2027-2028");
        expect("PUT", "/academic-years/current", admin, Map.of("academicYearId", year), null, 200);
        String firstOffer = createOffer(admin, year, "M1");
        String correctedOffer = createOffer(admin, year, "M2");
        String wrongYearOffer = createOffer(admin, next, "M1");
        expect("GET", "/academic-years", admin, null, null, 200);
        expect("GET", "/academic-years/" + year + "/offerings", admin, null, null, 200);
        expect("POST", "/academic-years/" + year + "/offerings", admin,
                Map.of("facultyCode", "fs", "facultyLabel", "Sciences", "programCode", "info",
                        "programLabel", "Informatique", "levelCode", "m1", "levelLabel", "M1"), null, 409);
        String records = "/records/" + id + "/academic-records";
        String annual = records + "/" + year;
        expect("POST", records, admin, Map.of("academicYearId", year, "offeringId", wrongYearOffer), null, 422);
        expect("GET", annual, admin, null, null, 404);
        var draft = expect("POST", records, admin, Map.of("academicYearId", year, "offeringId", firstOffer), null, 201);
        assertThat(draft.headers().firstValue("etag")).contains("\"v1\"");
        assertThat(expect("GET", annual, admin, null, null, 200).headers().firstValue("etag")).contains("\"v1\"");
        expect("POST", records, admin, Map.of("academicYearId", year, "offeringId", firstOffer), null, 409);
        assertThat(data(expect("GET", "/me", student, null, null, 200)).required("currentRecord").isNull()).isTrue();
        expect("PATCH", annual, admin, Map.of("offeringId", correctedOffer), null, 428);
        expect("PATCH", annual, admin, Map.of("offeringId", correctedOffer), "\"v1\"", 200);
        expect("POST", annual + "/validate", admin, null, "\"v1\"", 412);
        var validated = expect("POST", annual + "/validate", admin, null, "\"v2\"", 200);
        assertThat(data(validated).required("validatedAt").asString()).isNotBlank();
        String internal = "/internal/students/v1/records/" + id + "/academic-records/" + year + "/registration-context";
        assertThat(internal(internal, null, 401).required("code").asString()).isEqualTo("UNAUTHORIZED");
        assertThat(internal(internal, "bad-token", 401).required("code").asString()).isEqualTo("UNAUTHORIZED");
        JsonNode context = internal(internal, ENROLLMENT_TOKEN, 200);
        assertThat(context.required("studentId").asString()).isEqualTo(id);
        assertThat(context.required("authUserId").asString()).isEqualTo(STUDENT.toString());
        assertThat(context.required("offeringId").asString()).isEqualTo(correctedOffer);
        assertThat(context.required("status").asString()).isEqualTo("VALIDATED");
        assertThat(context.required("recordVersion").asInt()).isEqualTo(3);
        assertThat(internal("/internal/students/v1/offerings/" + correctedOffer, ENROLLMENT_TOKEN, 200)
                .required("yearCode").asString()).isEqualTo("2026-2027");
        assertThat(internal("/internal/students/v1/records/" + id, ENROLLMENT_TOKEN, 200)
                .required("matricule").asString()).isEqualTo(MATRICULE);
        internal("/internal/students/v1/offerings/" + UUID.randomUUID(), ENROLLMENT_TOKEN, 404);

        expect("POST", annual + "/validate", admin, null, "\"v3\"", 409);
        expect("PATCH", "/offerings/" + firstOffer, admin, Map.of("active", false), null, 200);
        Map<String, String> correction = Map.of("offeringId", firstOffer, "reason", "Correction du niveau attribué");
        expect("POST", annual + "/corrections", admin, correction, "\"v3\"", 422);
        expect("PATCH", "/offerings/" + firstOffer, admin, Map.of("active", true), null, 200);
        expect("POST", annual + "/corrections", admin,
                Map.of("offeringId", correctedOffer, "reason", "Même offre"), "\"v3\"", 400);
        expect("POST", annual + "/corrections", admin,
                Map.of("offeringId", firstOffer, "reason", "  x  "), "\"v3\"", 400);
        var fixed = expect("POST", annual + "/corrections", admin, correction, "\"v3\"", 200);
        assertThat(data(fixed).required("validatedAt")).isEqualTo(data(validated).required("validatedAt"));
        assertThat(data(expect("GET", "/me", student, null, null, 200)).required("currentRecord").required("level").asString())
                .isEqualTo("M1");
        var filtered = expect("GET", "/records?academicYearId=" + year + "&academicStatus=VALIDATED", admin, null, null, 200);
        assertThat(data(filtered).required("totalItems").asInt()).isEqualTo(1);
        expect("GET", "/records?size=101", admin, null, null, 400);
        expect("GET", "/records?academicStatus=VALIDATED", admin, null, null, 400);
        expect("PUT", "/academic-years/current", admin, Map.of("academicYearId", next), null, 200);
        JsonNode moved = data(expect("GET", "/me", student, null, null, 200));
        assertThat(moved.required("recordState").asString()).isEqualTo("AWAITING_ASSIGNMENT");
        assertThat(moved.required("history").size()).isEqualTo(1);
        JsonNode audit = data(expect("GET", "/records/" + id + "/audit", admin, null, null, 200));
        assertThat(audit.required("items").get(0).required("action").asString()).isEqualTo("RECORD_CORRECTED");
        assertThat(audit.required("totalItems").asInt()).isEqualTo(6);
        expect("POST", records, admin, Map.of("academicYearId", next, "offeringId", wrongYearOffer), null, 201);
        database.sql("""
                ALTER TABLE student_audit_events ADD CONSTRAINT test_audit_failure
                CHECK (action <> 'RECORD_VALIDATED') NOT VALID
                """).update();
        try {
            expect("POST", records + "/" + next + "/validate", admin, null, "\"v1\"", 500);
            JsonNode uncommitted = data(expect("GET", records + "/" + next, admin, null, null, 200));
            assertThat(uncommitted.required("status").asString()).isEqualTo("DRAFT");
            assertThat(uncommitted.required("version").asInt()).isEqualTo(1);
        } finally {
            database.sql("ALTER TABLE student_audit_events DROP CONSTRAINT test_audit_failure").update();
        }

    }

    private JsonNode internal(String path, String token, int status) throws Exception {
        var request = HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + path));
        if (token != null) request.header("X-Enrollment-Service-Token", token);
        var response = HTTP.send(request.build(), HttpResponse.BodyHandlers.ofString());
        assertThat(response.statusCode()).as("%s: %s", path, response.body()).isEqualTo(status);
        return data(response);
    }

    private String createYear(String admin, String code) throws Exception {
        return data(expect("POST", "/academic-years", admin,
                Map.of("code", code, "startsOn", code.substring(0, 4) + "-09-01", "endsOn", code.substring(5) + "-06-30"),
                null, 201)).required("id").asString();
    }

    private String createOffer(String admin, String year, String level) throws Exception {
        return data(expect("POST", "/academic-years/" + year + "/offerings", admin,
                Map.of("facultyCode", "FS", "facultyLabel", "Sciences", "programCode", "INFO",
                        "programLabel", "Informatique", "levelCode", level, "levelLabel", level), null, 201))
                .required("id").asString();
    }

    private HttpResponse<String> expect(String method, String path, String token, Object body, String match, int status)
            throws Exception {
        var response = HTTP.send(request(method, path, token, body, match), HttpResponse.BodyHandlers.ofString());
        assertThat(response.statusCode()).as("%s %s: %s", method, path, response.body()).isEqualTo(status);
        assertThat(response.headers().firstValue("cache-control")).hasValueSatisfying(value -> assertThat(value).contains("no-store"));
        if (status >= 400) {
            assertThat(data(response).required("requestId").asString()).isNotBlank();
        }
        return response;
    }

    private HttpRequest request(String method, String path, String token, Object body, String match) {
        var request = HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + "/api/students/v1" + path))
                .method(method, body == null ? HttpRequest.BodyPublishers.noBody()
                        : HttpRequest.BodyPublishers.ofString(JSON.writeValueAsString(body)));
        if (token != null) request.header("Authorization", "Bearer " + token);
        if (match != null) request.header("If-Match", match);
        if (body != null) request.header("Content-Type", "application/json");
        return request.build();
    }

    private static JsonNode data(HttpResponse<String> response) {
        return JSON.readTree(response.body());
    }

    private static String jwt(UUID subject, String role, String matricule, boolean registration, boolean expired) throws Exception {
        Instant now = Instant.now();
        var claims = new JWTClaimsSet.Builder().subject(subject.toString()).issuer("campusconnect-auth")
                .issueTime(Date.from(now.minusSeconds(120))).expirationTime(Date.from(now.plusSeconds(expired ? -5 : 600)))
                .claim("role", role).claim("matricule", matricule);
        if (registration) claims.claim("scope", "registration").audience("campusconnect-registration");
        SignedJWT token = new SignedJWT(new JWSHeader.Builder(JWSAlgorithm.HS256).type(JOSEObjectType.JWT).build(), claims.build());
        token.sign(new MACSigner(SECRET.getBytes(StandardCharsets.UTF_8)));
        return token.serialize();
    }
}
