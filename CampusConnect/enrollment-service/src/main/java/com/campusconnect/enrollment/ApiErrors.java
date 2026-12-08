package com.campusconnect.enrollment;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.UUID;
import org.slf4j.LoggerFactory;
import org.slf4j.MDC;
import org.springframework.dao.DataAccessException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.stereotype.Component;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.HandlerMethodValidationException;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;
import org.springframework.web.filter.OncePerRequestFilter;

final class ApiFailure extends RuntimeException {
    final HttpStatus status;
    final String code;

    ApiFailure(HttpStatus status, String code, String message) {
        super(message);
        this.status = status;
        this.code = code;
    }

    static ApiFailure invalid(String message) {
        return new ApiFailure(HttpStatus.BAD_REQUEST, "VALIDATION_ERROR", message);
    }

    static ApiFailure missing(String code, String message) {
        return new ApiFailure(HttpStatus.NOT_FOUND, code, message);
    }

    static ApiFailure conflict(String code, String message) {
        return new ApiFailure(HttpStatus.CONFLICT, code, message);
    }
}

record ApiError(String code, String message, Map<String, String> details, String requestId) {
    static ApiError of(String code, String message) {
        return new ApiError(code, message, Map.of(), RequestContext.id());
    }
}

@Component
class RequestContext extends OncePerRequestFilter {
    static String id() {
        return MDC.get("requestId");
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        String received = request.getHeader("X-Request-ID");
        String id = received != null && received.matches("[A-Za-z0-9._-]{1,64}")
                ? received : UUID.randomUUID().toString();
        response.setHeader("X-Request-ID", id);
        MDC.put("requestId", id);
        try {
            chain.doFilter(request, response);
        } finally {
            MDC.remove("requestId");
        }
    }
}

@RestControllerAdvice
class ApiErrors {
    @ExceptionHandler(ApiFailure.class)
    ResponseEntity<ApiError> failure(ApiFailure error) {
        return ResponseEntity.status(error.status).body(ApiError.of(error.code, error.getMessage()));
    }

    @ExceptionHandler(org.springframework.web.multipart.MaxUploadSizeExceededException.class)
    ResponseEntity<ApiError> tooLarge() {
        return ResponseEntity.status(413).body(ApiError.of("DOCUMENT_TOO_LARGE", "La pièce dépasse 5 Mio."));
    }

    @ExceptionHandler({org.springframework.web.multipart.support.MissingServletRequestPartException.class,
            org.springframework.web.bind.MissingRequestHeaderException.class,
            org.springframework.web.bind.MissingServletRequestParameterException.class})
    ResponseEntity<ApiError> missingInput(Exception ignored) {
        return ResponseEntity.badRequest().body(ApiError.of("VALIDATION_ERROR", "Paramètre ou pièce manquante."));
    }

    @ExceptionHandler(DataAccessException.class)
    ResponseEntity<ApiError> persistenceFailure(DataAccessException error) {
        LoggerFactory.getLogger(ApiErrors.class).error("Enrollment database request failed. requestId={}, failure={}",
                RequestContext.id(), error.getClass().getSimpleName());
        return ResponseEntity.internalServerError().body(ApiError.of(
                "INTERNAL_ERROR", "Impossible d’enregistrer ou de lire le dossier. Réessayez."));
    }

    @ExceptionHandler(MethodArgumentNotValidException.class)
    ResponseEntity<ApiError> invalidFields(MethodArgumentNotValidException error) {
        Map<String, String> fields = new LinkedHashMap<>();
        error.getBindingResult().getFieldErrors().forEach(field ->
                fields.putIfAbsent(field.getField(), field.getDefaultMessage()));
        return ResponseEntity.badRequest().body(new ApiError(
                "VALIDATION_ERROR", "Vérifiez les champs signalés.", fields, RequestContext.id()));
    }

    @ExceptionHandler({HttpMessageNotReadableException.class, MethodArgumentTypeMismatchException.class,
            HandlerMethodValidationException.class})
    ResponseEntity<ApiError> invalidRequest(Exception error) {
        return ResponseEntity.badRequest().body(ApiError.of("VALIDATION_ERROR", "Paramètre ou contenu invalide."));
    }
}
