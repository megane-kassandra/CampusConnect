package com.campusconnect.payment_service.infrastructure.gateway;

import com.campusconnect.payment_service.domain.model.PaymentMethod;
import com.campusconnect.payment_service.domain.model.ProviderStatus;
import com.campusconnect.payment_service.domain.port.PaymentGateway;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

import java.util.Map;

@Component
@ConditionalOnProperty(name = "app.payment.provider", havingValue = "fapshi")
public class FapshiPaymentGateway implements PaymentGateway {

    private final RestClient restClient;

    public FapshiPaymentGateway(
            @Value("${FAPSHI_API_USER}") String apiUser,
            @Value("${FAPSHI_API_KEY}") String apiKey,
            @Value("${app.payment.fapshi.base-url:https://sandbox.fapshi.com}") String baseUrl) {
        this.restClient = RestClient.builder()
                .baseUrl(baseUrl)
                .defaultHeader("apiuser", apiUser)
                .defaultHeader("apikey", apiKey)
                .build();
    }

    @Override
    public String name() { return "fapshi"; }

    @Override
    public boolean supports(PaymentMethod method) { return true; }

    @Override
    public InitResult initiate(InitRequest request) {
        try {
            String medium = request.method().name();
            var response = restClient.post()
                    .uri("/initiate-pay")
                    .body(Map.of(
                            "amount", request.amount(),
                            "currency", request.currency(),
                            "phone", request.phone(),
                            "medium", medium,
                            "message", request.description()
                    ))
                    .retrieve()
                    .body(Map.class);

            if (response != null && response.containsKey("transId")) {
                return new InitResult((String) response.get("transId"), ProviderStatus.PENDING);
            }
            throw new UnavailableException("Réponse invalide de Fapshi", null);
        } catch (Exception e) {
            throw new UnavailableException("Erreur Fapshi", e);
        }
    }

    @Override
    public ProviderStatus checkStatus(String providerRef) {
        try {
            var response = restClient.get()
                    .uri("/payment-status/{transId}", providerRef)
                    .retrieve()
                    .body(Map.class);
            if (response != null && response.containsKey("status")) {
                String status = (String) response.get("status");
                return switch (status.toUpperCase()) {
                    case "SUCCESSFUL" -> ProviderStatus.SUCCESSFUL;
                    case "FAILED" -> ProviderStatus.FAILED;
                    case "EXPIRED" -> ProviderStatus.EXPIRED;
                    default -> ProviderStatus.PENDING;
                };
            }
            return ProviderStatus.PENDING;
        } catch (Exception e) {
            return ProviderStatus.PENDING;
        }
    }
}
