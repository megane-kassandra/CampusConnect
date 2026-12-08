package com.campusconnect.payment_service.application.dto;

import com.campusconnect.payment_service.domain.model.FeeType;
import com.campusconnect.payment_service.domain.model.PaymentMethod;
import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import java.math.BigDecimal;

public record PaymentRequest(
        @NotNull @DecimalMin("100") BigDecimal amount,
        @NotNull FeeType feeType,
        @NotNull PaymentMethod paymentMethod,
        @NotBlank String payerPhone,
        @NotBlank String academicYear,
        String payerEmail
) {}
