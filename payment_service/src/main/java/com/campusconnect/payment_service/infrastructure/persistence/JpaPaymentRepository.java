package com.campusconnect.payment_service.infrastructure.persistence;

import com.campusconnect.payment_service.domain.model.*;
import com.campusconnect.payment_service.domain.port.PaymentRepository;
import org.springframework.stereotype.Repository;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

@Repository
public class JpaPaymentRepository implements PaymentRepository {
    private final ConcurrentHashMap<UUID, Payment> db = new ConcurrentHashMap<>();

    @Override public Optional<Payment> findById(UUID id) { return Optional.ofNullable(db.get(id)); }
    @Override public Optional<Payment> findByUserIdAndIdempotencyKey(UUID userId, String key) {
        return db.values().stream().filter(p -> p.getUserId().equals(userId) && p.getIdempotencyKey().equals(key)).findFirst();
    }
    @Override public Optional<Payment> findByProviderRef(String ref) {
        return db.values().stream().filter(p -> ref.equals(p.getProviderRef())).findFirst();
    }
    @Override public Payment saveNew(Payment payment) { db.put(payment.getId(), payment); return payment; }
    @Override public Payment save(Payment payment) { db.put(payment.getId(), payment); return payment; }
    @Override public PageResult<Payment> search(PaymentSearchCriteria criteria, PageQuery page) {
        return new PageResult<>(List.copyOf(db.values()), 0, 100, db.size());
    }
    @Override public List<Payment> findPendingCreatedBefore(Instant threshold, int limit) { return List.of(); }
}
