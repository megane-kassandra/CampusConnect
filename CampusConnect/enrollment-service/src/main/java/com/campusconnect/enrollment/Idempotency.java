package com.campusconnect.enrollment;

import static com.campusconnect.enrollment.Domain.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.Optional;
import java.util.UUID;
import java.util.function.Function;
import java.util.function.Supplier;
import org.springframework.stereotype.Component;

@Component
class Idempotency {
    private final EnrollmentStore store;

    Idempotency(EnrollmentStore store) {
        this.store = store;
    }

    String key(String value) {
        if (value == null || !value.matches("[A-Za-z0-9._:-]{1,128}"))
            throw ApiFailure.invalid("Idempotency-Key est obligatoire et doit contenir au plus 128 caractères autorisés.");
        return value;
    }

    String hash(Object payload) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
                    .digest(store.encode(canonical(payload)).getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException error) {
            throw new IllegalStateException(error);
        }
    }

    private Object canonical(Object payload) {
        return canonicalNode(new tools.jackson.databind.json.JsonMapper().readTree(store.encode(payload)));
    }

    private Object canonicalNode(tools.jackson.databind.JsonNode node) {
        if (node.isObject()) {
            var fields = new java.util.TreeMap<String,Object>();
            node.properties().forEach(entry -> fields.put(entry.getKey(),canonicalNode(entry.getValue())));
            return fields;
        }
        if (node.isArray()) {
            var items = new java.util.ArrayList<>();
            node.forEach(child -> items.add(canonicalNode(child)));
            return items;
        }
        return node;
    }

    <T> Optional<T> previous(Actor actor,String action,String key,String hash,Class<T> cls) {
        return store.replay(actor,action,key).map(replay -> {
            if (!hash.equals(replay.fingerprint())) throw conflict("IDEMPOTENCY_KEY_REUSED",
                    "Cette clé a déjà servi pour une requête différente.");
            return store.fromNode(replay.response(),cls);
        });
    }

    <T> T execute(Actor actor,String action,String key,String hash,Class<T> type,
                  Supplier<T> command,Function<T,UUID> resource) {
        if (!store.reserve(actor,action,key,hash)) return previous(actor,action,key,hash,type).orElseThrow();
        T result=command.get();
        store.remember(actor,action,key,resource.apply(result),result);
        return result;
    }
}
