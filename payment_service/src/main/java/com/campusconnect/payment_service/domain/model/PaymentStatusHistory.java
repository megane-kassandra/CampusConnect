package com.campusconnect.payment_service.domain.model;

import jakarta.persistence.*;
import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "payment_status_history")
public class PaymentStatusHistory {
    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;
    @Column(nullable = false)
    private UUID paymentId;
    @Enumerated(EnumType.STRING)
    private PaymentStatus fromStatus;
    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    private PaymentStatus toStatus;
    @Column(nullable = false, length = 64)
    private String actor;
    @Column(length = 200)
    private String reason;
    @Column(nullable = false)
    private Instant createdAt;

    protected PaymentStatusHistory() {}

    public PaymentStatusHistory(StatusChange change) {
        this.paymentId = change.paymentId();
        this.fromStatus = change.from();
        this.toStatus = change.to();
        this.actor = change.actor();
        this.reason = change.reason();
        this.createdAt = change.at();
    }

    public StatusChange toStatusChange() { return new StatusChange(paymentId, fromStatus, toStatus, actor, reason, createdAt); }
}
