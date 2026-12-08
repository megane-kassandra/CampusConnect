package com.campusconnect.payment_service.application.service;

import com.campusconnect.payment_service.application.dto.PaymentRequest;
import com.campusconnect.payment_service.application.dto.PaymentResponse;
import com.campusconnect.payment_service.domain.exception.DomainException;
import com.campusconnect.payment_service.domain.exception.ErrorCode;
import com.campusconnect.payment_service.domain.model.*;
import com.campusconnect.payment_service.domain.port.*;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.util.UUID;

@Service
public class PaymentService {
    private final PaymentRepository paymentRepository;
    private final PaymentHistoryRepository historyRepository;
    private final PaymentGateway paymentGateway;
    private final ActorProvider actorProvider;

    public PaymentService(PaymentRepository paymentRepository,
                          PaymentHistoryRepository historyRepository,
                          PaymentGateway paymentGateway,
                          ActorProvider actorProvider) {
        this.paymentRepository = paymentRepository;
        this.historyRepository = historyRepository;
        this.paymentGateway = paymentGateway;
        this.actorProvider = actorProvider;
    }

    @Transactional
    public PaymentResponse initiatePayment(PaymentRequest request, String idempotencyKey) {
        Actor actor = actorProvider.current();
        if (actor.role() != Role.STUDENT && actor.role() != Role.ADMIN) {
            throw DomainException.forbidden("Seuls les étudiants ou admins peuvent payer");
        }

        // 1. Vérification de l'idempotence
        var existing = paymentRepository.findByUserIdAndIdempotencyKey(actor.userId(), idempotencyKey);
        if (existing.isPresent()) {
            Payment p = existing.get();
            NewPayment newReq = new NewPayment(actor.userId(), actor.matricule(), actor.email(), request.payerPhone(),
                    request.academicYear(), request.feeType(), request.amount(), request.paymentMethod(), idempotencyKey);
            if (p.sameRequestAs(newReq)) {
                return PaymentResponse.from(p);
            }
            throw new DomainException(ErrorCode.IDEMPOTENCY_KEY_REUSED, "Clé d'idempotence réutilisée avec des données différentes");
        }

        // 2. Création de l'entité
        NewPayment newPayment = new NewPayment(actor.userId(), actor.matricule(), request.payerEmail(),
                request.payerPhone(), request.academicYear(), request.feeType(), request.amount(),
                request.paymentMethod(), idempotencyKey);

        Instant now = Instant.now();
        Payment payment = Payment.createPending(newPayment, paymentGateway.name(), "XAF", now);

        // 3. Sauvegarde initiale (PENDING)
        paymentRepository.saveNew(payment);
        historyRepository.append(StatusChange.initial(payment.getId(), actor.userId().toString(), now));

        // 4. Appel à la passerelle (Hors transaction idéalement, simplifié ici)
        PaymentGateway.InitResult initResult = paymentGateway.initiate(
                new PaymentGateway.InitRequest(payment.getId(), payment.getAmount(), payment.getCurrency(),
                        payment.getPayerPhone(), payment.getPaymentMethod(), "Frais " + payment.getFeeType())
        );

        // 5. Mise à jour avec la référence fournisseur
        payment.attachProviderRef(initResult.providerRef(), Instant.now());
        paymentRepository.save(payment);

        return PaymentResponse.from(payment);
    }
}
