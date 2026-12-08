package com.campusconnect.payment_service.domain.port;

import com.campusconnect.payment_service.domain.model.StatusChange;
import java.util.List;
import java.util.UUID;

public interface PaymentHistoryRepository {
    void append(StatusChange change);
    List<StatusChange> findByPaymentId(UUID paymentId);
}
