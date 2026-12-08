package com.campusconnect.payment_service.domain.exception;

public class DuplicateIdempotencyKeyException extends RuntimeException {
    public DuplicateIdempotencyKeyException(Throwable cause) {
        super("Clé d'idempotence déjà utilisée", cause);
    }
}
