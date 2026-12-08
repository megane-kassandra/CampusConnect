package com.campusconnect.payment_service.domain.port;

import com.campusconnect.payment_service.domain.model.OutboxEvent;
import java.util.List;

public interface OutboxRepository {
    void save(OutboxEvent event);
    List<OutboxEvent> findUnpublished(int limit);
}
