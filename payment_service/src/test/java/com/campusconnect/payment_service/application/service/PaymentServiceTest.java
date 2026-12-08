package com.campusconnect.payment_service.application.service;

import com.campusconnect.payment_service.application.dto.PaymentRequest;
import com.campusconnect.payment_service.domain.model.*;
import com.campusconnect.payment_service.domain.port.*;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import java.math.BigDecimal;
import java.util.Optional;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.*;

@ExtendWith(MockitoExtension.class)
class PaymentServiceTest {

    @Mock
    private PaymentRepository paymentRepository;
    @Mock
    private PaymentHistoryRepository historyRepository;
    @Mock
    private PaymentGateway paymentGateway;
    @Mock
    private ActorProvider actorProvider;

    @InjectMocks
    private PaymentService paymentService;

    private Actor testActor;
    private PaymentRequest testRequest;

    @BeforeEach
    void setUp() {
        testActor = new Actor(UUID.randomUUID(), Role.STUDENT, "CC123", "test@mail.com");
        testRequest = new PaymentRequest(new BigDecimal("1000"), FeeType.TUITION, PaymentMethod.MTN_MOMO, "237600000000", "2026-2027", "test@mail.com");
        
        lenient().when(actorProvider.current()).thenReturn(testActor);
    }

    @Test
    void initiatePayment_ShouldCreateNewPayment() {
        when(paymentRepository.findByUserIdAndIdempotencyKey(any(), any())).thenReturn(Optional.empty());
        when(paymentGateway.name()).thenReturn("mock");
        when(paymentGateway.initiate(any())).thenReturn(new PaymentGateway.InitResult("REF-123", ProviderStatus.PENDING));

        var response = paymentService.initiatePayment(testRequest, "idemp-key-1");

        assertNotNull(response);
        assertEquals("PENDING", response.status());
        
        // CORRECTION ICI : 1 saveNew et 1 save
        verify(paymentRepository, times(1)).saveNew(any(Payment.class));
        verify(paymentRepository, times(1)).save(any(Payment.class));
        verify(historyRepository, times(1)).append(any());
    }

    @Test
    void initiatePayment_ShouldReturnExisting_WhenIdempotencyKeyMatches() {
        NewPayment newReq = new NewPayment(testActor.userId(), testActor.matricule(), testActor.email(), testRequest.payerPhone(), testRequest.academicYear(), testRequest.feeType(), testRequest.amount(), testRequest.paymentMethod(), "idemp-key-1");
        Payment existingPayment = Payment.createPending(newReq, "mock", "XAF", java.time.Instant.now());
        
        when(paymentRepository.findByUserIdAndIdempotencyKey(any(), eq("idemp-key-1"))).thenReturn(Optional.of(existingPayment));

        var response = paymentService.initiatePayment(testRequest, "idemp-key-1");

        assertNotNull(response);
        assertEquals(existingPayment.getId(), response.id());
        verify(paymentGateway, never()).initiate(any());
    }
}
