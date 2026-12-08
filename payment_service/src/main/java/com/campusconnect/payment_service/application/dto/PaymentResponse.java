package com.campusconnect.payment_service.application.dto;

import com.campusconnect.payment_service.domain.model.Payment;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;

public record PaymentResponse(
        UUID id, BigDecimal amount, String status, String paymentMethod,
        String payerPhone, String academicYear, String providerRef, Instant createdAt
) {
    public static PaymentResponse from(Payment p) {
        return new PaymentResponse(p.getId(), p.getAmount(), p.getStatus().name(),
                p.getPaymentMethod().name(), p.getPayerPhone(), p.getAcademicYear(),
                p.getProviderRef(), p.getCreatedAt());
    }
}
