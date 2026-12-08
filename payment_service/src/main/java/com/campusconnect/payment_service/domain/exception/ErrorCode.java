package com.campusconnect.payment_service.domain.exception;

public enum ErrorCode {
    VALIDATION_ERROR(400),
    UNAUTHORIZED(401),
    FORBIDDEN(403),
    NOT_FOUND(404),
    CONFLICT(409),
    ILLEGAL_STATUS_TRANSITION(409),
    CONCURRENT_UPDATE(409),
    IDEMPOTENCY_KEY_REUSED(422),
    PAYMENT_REJECTED(422),
    INTERNAL_ERROR(500),
    PAYMENT_PROVIDER_UNAVAILABLE(502);

    private final int httpStatus;
    ErrorCode(int httpStatus) { this.httpStatus = httpStatus; }
    public int httpStatus() { return httpStatus; }
}
