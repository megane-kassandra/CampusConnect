package com.campusconnect.payment_service.domain.model;

import com.campusconnect.payment_service.domain.exception.DomainException;

public record PageQuery(int page, int size, String sortField, boolean ascending) {
    public static final int MAX_SIZE = 100;
    public PageQuery {
        if (page < 0) throw DomainException.validation("page", "page doit être supérieur ou égal à 0");
        if (size < 1 || size > MAX_SIZE) throw DomainException.validation("size", "size doit être compris entre 1 et " + MAX_SIZE);
    }
}
