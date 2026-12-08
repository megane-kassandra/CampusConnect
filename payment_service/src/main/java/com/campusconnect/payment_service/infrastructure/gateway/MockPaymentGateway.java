package com.campusconnect.payment_service.infrastructure.gateway;

import com.campusconnect.payment_service.domain.model.PaymentMethod;
import com.campusconnect.payment_service.domain.model.ProviderStatus;
import com.campusconnect.payment_service.domain.port.PaymentGateway;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;

import java.util.UUID;

@Component
@ConditionalOnProperty(name = "app.payment.provider", havingValue = "mock", matchIfMissing = true)
public class MockPaymentGateway implements PaymentGateway {

    @Override
    public String name() { return "mock"; }

    @Override
    public boolean supports(PaymentMethod method) { return true; }

    @Override
    public InitResult initiate(InitRequest request) {
        return new InitResult("MOCK-" + UUID.randomUUID().toString().substring(0, 8).toUpperCase(), ProviderStatus.PENDING);
    }

    @Override
    public ProviderStatus checkStatus(String providerRef) {
        return ProviderStatus.PENDING;
    }
}
