package com.campusconnect.payment_service.application.service;

import com.campusconnect.payment_service.domain.model.Actor;
import com.campusconnect.payment_service.domain.model.Role;
import com.campusconnect.payment_service.domain.port.ActorProvider;
import org.springframework.stereotype.Component;
import java.util.UUID;

@Component
public class StubActorProvider implements ActorProvider {
    // Simule un étudiant connecté pour tester sans le JWT pour l'instant
    @Override
    public Actor current() {
        return new Actor(UUID.randomUUID(), Role.STUDENT, "CC20260001", "etudiant@campusconnect.cm");
    }
}
