package com.campusconnect.payment_service.infrastructure.persistence;

import com.campusconnect.payment_service.domain.model.OutboxEvent;
import com.campusconnect.payment_service.domain.port.OutboxRepository;
import org.springframework.stereotype.Repository;
import java.util.List;

@Repository
public class JpaOutboxRepository implements OutboxRepository {
    @Override public void save(OutboxEvent event) { /* Stub */ }
    @Override public List<OutboxEvent> findUnpublished(int limit) { return List.of(); }
}
