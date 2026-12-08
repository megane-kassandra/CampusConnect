package com.campusconnect.payment_service.domain.port;

public interface EventPublisher {
    void publish(String topic, String key, String payload);
    class PublicationException extends RuntimeException {
        public PublicationException(String message, Throwable cause) { super(message, cause); }
    }
}
