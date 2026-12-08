package com.campusconnect.payment_service.domain.port;

import com.campusconnect.payment_service.domain.model.Actor;

public interface ActorProvider {
    Actor current();
}
