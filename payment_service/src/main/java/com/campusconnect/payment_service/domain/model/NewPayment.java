package com.campusconnect.payment_service.domain.model;

import java.math.BigDecimal;
import java.util.UUID;

public record NewPayment(
        UUID userId, String matricule, String payerEmail, String payerPhone,
        String academicYear, FeeType feeType, BigDecimal amount, PaymentMethod method, String idempotencyKey) {
}
