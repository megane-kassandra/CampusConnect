package com.campusconnect.payment_service.infrastructure.persistence;

import com.campusconnect.payment_service.domain.model.StatusChange;
import com.campusconnect.payment_service.domain.port.PaymentHistoryRepository;
import org.springframework.stereotype.Repository;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

@Repository
public class JpaPaymentHistoryRepository implements PaymentHistoryRepository {
    private final List<StatusChange> history = new ArrayList<>();
    @Override public void append(StatusChange change) { history.add(change); }
    @Override public List<StatusChange> findByPaymentId(UUID paymentId) {
        return history.stream().filter(h -> h.paymentId().equals(paymentId)).toList();
    }
}
