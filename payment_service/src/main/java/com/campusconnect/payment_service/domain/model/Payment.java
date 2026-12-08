package com.campusconnect.payment_service.domain.model;

import com.campusconnect.payment_service.domain.exception.DomainException;
import com.campusconnect.payment_service.domain.exception.ErrorCode;
import jakarta.persistence.*;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.Objects;
import java.util.Optional;
import java.util.UUID;

@Entity
@Table(name = "payments")
public class Payment {
    @Id
    private UUID id;
    @Column(nullable = false, updatable = false)
    private UUID userId;
    @Column(length = 11)
    private String matricule;
    @Column(length = 254)
    private String payerEmail;
    @Column(nullable = false, length = 16)
    private String payerPhone;
    @Column(nullable = false, length = 9)
    private String academicYear;
    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    private FeeType feeType;
    @Column(nullable = false)
    private BigDecimal amount;
    @org.hibernate.annotations.JdbcTypeCode(org.hibernate.type.SqlTypes.CHAR)
    @Column(nullable = false, length = 3)
    private String currency;
    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    private PaymentMethod paymentMethod;
    @Column(nullable = false, length = 20)
    private String provider;
    @Column(length = 64)
    private String providerRef;
    @Column(nullable = false, length = 64)
    private String idempotencyKey;
    @Enumerated(EnumType.STRING)
    @Column(nullable = false)
    private PaymentStatus status;
    @Column(length = 200)
    private String failureReason;
    private Instant paidAt;
    @Version
    private Long version;
    @Column(nullable = false)
    private Instant createdAt;
    @Column(nullable = false)
    private Instant updatedAt;

    protected Payment() {}

    public static Payment createPending(NewPayment data, String provider, String currency, Instant now) {
        Objects.requireNonNull(data, "data");
        if (data.amount() == null || data.amount().signum() <= 0) throw DomainException.validation("amount", "Le montant doit être strictement positif");
        if (data.amount().stripTrailingZeros().scale() > 0) throw DomainException.validation("amount", "Le montant en XAF ne comporte pas de décimales");
        if (data.payerPhone() == null || data.payerPhone().isBlank()) throw DomainException.validation("phone", "Le numéro de téléphone est obligatoire");
        
        Payment p = new Payment();
        p.id = UUID.randomUUID();
        p.userId = Objects.requireNonNull(data.userId(), "userId");
        p.matricule = data.matricule();
        p.payerEmail = data.payerEmail();
        p.payerPhone = data.payerPhone();
        p.academicYear = Objects.requireNonNull(data.academicYear(), "academicYear");
        p.feeType = Objects.requireNonNull(data.feeType(), "feeType");
        p.amount = data.amount().setScale(0);
        p.currency = Objects.requireNonNull(currency, "currency");
        p.paymentMethod = Objects.requireNonNull(data.method(), "method");
        p.provider = Objects.requireNonNull(provider, "provider");
        p.idempotencyKey = Objects.requireNonNull(data.idempotencyKey(), "idempotencyKey");
        p.status = PaymentStatus.PENDING;
        p.createdAt = now;
        p.updatedAt = now;
        return p;
    }

    public void attachProviderRef(String ref, Instant now) {
        if (ref == null || ref.isBlank()) throw DomainException.validation("providerRef", "Référence de l'agrégateur vide");
        if (providerRef != null) {
            if (providerRef.equals(ref)) return;
            throw new DomainException(ErrorCode.CONFLICT, "Une autre référence est déjà associée à ce paiement");
        }
        this.providerRef = ref;
        this.updatedAt = now;
    }

    public Optional<StatusChange> applyProviderOutcome(ProviderStatus outcome, Instant now, String actor) {
        return switch (outcome) {
            case SUCCESSFUL -> {
                if (status == PaymentStatus.COMPLETED) yield Optional.empty();
                String reason = status == PaymentStatus.PENDING ? "PROVIDER_CONFIRMED" : "LATE_CONFIRMATION";
                yield Optional.of(transition(PaymentStatus.COMPLETED, now, actor, reason));
            }
            case FAILED -> status == PaymentStatus.PENDING ? Optional.of(transition(PaymentStatus.FAILED, now, actor, "PROVIDER_FAILED")) : Optional.empty();
            case EXPIRED -> status == PaymentStatus.PENDING ? Optional.of(transition(PaymentStatus.EXPIRED, now, actor, "PROVIDER_EXPIRED")) : Optional.empty();
            case PENDING -> Optional.empty();
        };
    }

    public StatusChange markFailed(Instant now, String actor, String reason) {
        requirePending(PaymentStatus.FAILED);
        return transition(PaymentStatus.FAILED, now, actor, reason);
    }

    public StatusChange expire(Instant now, String actor, String reason) {
        requirePending(PaymentStatus.EXPIRED);
        return transition(PaymentStatus.EXPIRED, now, actor, reason);
    }

    public boolean sameRequestAs(NewPayment data) {
        return amount.compareTo(data.amount()) == 0 && feeType == data.feeType() && paymentMethod == data.method() && academicYear.equals(data.academicYear()) && payerPhone.equals(data.payerPhone());
    }

    public boolean isOwnedBy(UUID candidate) { return userId.equals(candidate); }

    private void requirePending(PaymentStatus target) {
        if (status != PaymentStatus.PENDING) throw new DomainException(ErrorCode.ILLEGAL_STATUS_TRANSITION, "Transition interdite : " + status + " → " + target);
    }

    private StatusChange transition(PaymentStatus to, Instant now, String actor, String reason) {
        PaymentStatus from = this.status;
        this.status = to;
        this.updatedAt = now;
        if (to == PaymentStatus.COMPLETED) { this.paidAt = now; this.failureReason = null; } else { this.failureReason = reason; }
        return new StatusChange(id, from, to, actor, reason, now);
    }

    public UUID getId() { return id; }
    public UUID getUserId() { return userId; }
    public String getMatricule() { return matricule; }
    public String getPayerEmail() { return payerEmail; }
    public String getPayerPhone() { return payerPhone; }
    public String getAcademicYear() { return academicYear; }
    public FeeType getFeeType() { return feeType; }
    public BigDecimal getAmount() { return amount; }
    public String getCurrency() { return currency; }
    public PaymentMethod getPaymentMethod() { return paymentMethod; }
    public String getProvider() { return provider; }
    public String getProviderRef() { return providerRef; }
    public String getIdempotencyKey() { return idempotencyKey; }
    public PaymentStatus getStatus() { return status; }
    public String getFailureReason() { return failureReason; }
    public Instant getPaidAt() { return paidAt; }
    public Long getVersion() { return version; }
    public Instant getCreatedAt() { return createdAt; }
    public Instant getUpdatedAt() { return updatedAt; }
}
