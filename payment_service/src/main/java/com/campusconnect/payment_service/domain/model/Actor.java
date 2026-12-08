package com.campusconnect.payment_service.domain.model;

import java.util.Objects;
import java.util.UUID;

public record Actor(UUID userId, Role role, String matricule, String email) {
    public Actor {
        Objects.requireNonNull(userId, "userId");
        Objects.requireNonNull(role, "role");
    }
}
