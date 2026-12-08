package com.campusconnect.payment_service.domain.model;

import java.time.Instant;
import java.util.UUID;

public record StatusChange(UUID paymentId, PaymentStatus from, PaymentStatus to, String actor, String reason, Instant at) {
    public static StatusChange initial(UUID paymentId, String actor, Instant at) {
        return new StatusChange(paymentId, null, PaymentStatus.PENDING, actor, "CREATED", at);
    }
}
