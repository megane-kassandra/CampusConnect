package com.campusconnect.payment_service.domain.port;

import com.campusconnect.payment_service.domain.model.*;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

public interface PaymentRepository {
    Optional<Payment> findById(UUID id);
    Optional<Payment> findByUserIdAndIdempotencyKey(UUID userId, String idempotencyKey);
    Optional<Payment> findByProviderRef(String providerRef);
    Payment saveNew(Payment payment);
    Payment save(Payment payment);
    PageResult<Payment> search(PaymentSearchCriteria criteria, PageQuery page);
    List<Payment> findPendingCreatedBefore(Instant threshold, int limit);
}
