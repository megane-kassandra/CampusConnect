package com.campusconnect.payment_service.domain.port;

import com.campusconnect.payment_service.domain.model.PaymentMethod;
import com.campusconnect.payment_service.domain.model.ProviderStatus;
import java.math.BigDecimal;
import java.util.UUID;

public interface PaymentGateway {
    String name();
    boolean supports(PaymentMethod method);
    InitResult initiate(InitRequest request);
    ProviderStatus checkStatus(String providerRef);

    record InitRequest(UUID paymentId, BigDecimal amount, String currency, String phone, PaymentMethod method, String description) {}
    record InitResult(String providerRef, ProviderStatus status) {}

    class UnavailableException extends RuntimeException {
        public UnavailableException(String message, Throwable cause) { super(message, cause); }
    }
    class RejectedException extends RuntimeException {
        public RejectedException(String message) { super(message); }
    }
}
