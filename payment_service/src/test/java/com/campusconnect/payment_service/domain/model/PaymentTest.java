package com.campusconnect.payment_service.domain.model;

import com.campusconnect.payment_service.domain.exception.DomainException;
import org.junit.jupiter.api.Test;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;
import static org.junit.jupiter.api.Assertions.*;

class PaymentTest {

    @Test
    void createPending_ShouldInitializeCorrectly() {
        NewPayment data = new NewPayment(UUID.randomUUID(), "CC123", "test@mail.com", "237600000000",
                "2026-2027", FeeType.TUITION, new BigDecimal("5000"), PaymentMethod.MTN_MOMO, "key-123");
        
        Payment payment = Payment.createPending(data, "mock", "XAF", Instant.now());
        
        assertNotNull(payment.getId());
        assertEquals(PaymentStatus.PENDING, payment.getStatus());
        assertEquals(new BigDecimal("5000"), payment.getAmount());
    }

    @Test
    void createPending_ShouldThrowException_IfAmountHasDecimals() {
        NewPayment data = new NewPayment(UUID.randomUUID(), "CC123", "test@mail.com", "237600000000",
                "2026-2027", FeeType.TUITION, new BigDecimal("5000.50"), PaymentMethod.MTN_MOMO, "key-123");
        
        assertThrows(DomainException.class, () -> Payment.createPending(data, "mock", "XAF", Instant.now()));
    }

    @Test
    void applyProviderOutcome_ShouldTransitionToCompleted() {
        NewPayment data = new NewPayment(UUID.randomUUID(), "CC123", null, "237600000000",
                "2026-2027", FeeType.TUITION, new BigDecimal("5000"), PaymentMethod.MTN_MOMO, "key-123");
        Payment payment = Payment.createPending(data, "mock", "XAF", Instant.now());
        
        var change = payment.applyProviderOutcome(ProviderStatus.SUCCESSFUL, Instant.now(), "SYSTEM");
        
        assertTrue(change.isPresent());
        assertEquals(PaymentStatus.COMPLETED, payment.getStatus());
    }
}
