package com.campusconnect.payment_service.domain.model;

import java.util.UUID;

public record PaymentSearchCriteria(PaymentStatus status, FeeType feeType, String academicYear, UUID userId) {
    public static PaymentSearchCriteria none() { return new PaymentSearchCriteria(null, null, null, null); }
    public PaymentSearchCriteria withUserId(UUID userId) { return new PaymentSearchCriteria(status, feeType, academicYear, userId); }
}
