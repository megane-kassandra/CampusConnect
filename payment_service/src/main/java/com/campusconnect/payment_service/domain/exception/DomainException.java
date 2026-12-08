package com.campusconnect.payment_service.domain.exception;

import java.util.Map;

public class DomainException extends RuntimeException {
    private final ErrorCode code;
    private final Map<String, String> details;

    public DomainException(ErrorCode code, String message) {
        this(code, message, Map.of());
    }

    public DomainException(ErrorCode code, String message, Map<String, String> details) {
        super(message);
        this.code = code;
        this.details = Map.copyOf(details);
    }

    public ErrorCode code() { return code; }
    public int httpStatus() { return code.httpStatus(); }
    public Map<String, String> details() { return details; }

    public static DomainException validation(String field, String message) {
        return new DomainException(ErrorCode.VALIDATION_ERROR, message, Map.of("field", field));
    }

    public static DomainException forbidden(String message) {
        return new DomainException(ErrorCode.FORBIDDEN, message);
    }

    public static DomainException notFound(String message) {
        return new DomainException(ErrorCode.NOT_FOUND, message);
    }
}
