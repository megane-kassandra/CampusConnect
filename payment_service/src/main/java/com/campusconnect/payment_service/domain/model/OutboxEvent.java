package com.campusconnect.payment_service.domain.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;

import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

/**
 * Événement à publier sur Kafka. Il est enregistré dans la MÊME transaction que le changement de statut
 * (Transactional Outbox), puis publié par un relais : pas d'événement fantôme, pas d'événement perdu.
 */
@Entity
@Table(name = "outbox_events")
public class OutboxEvent {

    @Id
    private UUID id;

    @Column(nullable = false)
    private UUID aggregateId;

    @Column(nullable = false, length = 100)
    private String topic;

    @Column(nullable = false, length = 64)
    private String eventKey;

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(nullable = false, columnDefinition = "jsonb")
    private String payload;

    @Column(nullable = false)
    private Instant createdAt;

    private Instant publishedAt;

    protected OutboxEvent() {
        // JPA
    }

    public static OutboxEvent of(UUID id, UUID aggregateId, String topic, String eventKey, String payload, Instant now) {
        OutboxEvent e = new OutboxEvent();
        e.id = id;
        e.aggregateId = aggregateId;
        e.topic = topic;
        e.eventKey = eventKey;
        e.payload = payload;
        e.createdAt = now;
        return e;
    }

    public void markPublished(Instant at) {
        this.publishedAt = at;
    }

    public boolean isPublished() { 
        return publishedAt != null; 
    }
    
    public UUID getId() { 
        return id; 
    }
    
    public UUID getAggregateId() { 
        return aggregateId; 
    }
    
    public String getTopic() { 
        return topic; 
    }
    
    public String getEventKey() { 
        return eventKey; 
    }
    
    public String getPayload() { 
        return payload; 
    }
    
    public Instant getCreatedAt() { 
        return createdAt; 
    }
    
    public Instant getPublishedAt() { 
        return publishedAt; 
    }
}
