package com.campusconnect.enrollment;

import static com.campusconnect.enrollment.Domain.*;
import static org.assertj.core.api.Assertions.*;
import java.time.Instant;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockMultipartFile;

class EnrollmentRulesTest {
    @Test
    void campaignOpensInclusivelyAndClosesExclusively() {
        Instant open=Instant.parse("2026-09-01T07:00:00Z");
        Instant close=Instant.parse("2026-10-01T22:59:00Z");
        Campaign campaign=new Campaign(UUID.randomUUID(),"L1",CampaignState.PUBLIEE,open,close,1,1,null,null,null);
        assertThat(campaign.open(open.minusMillis(1))).isFalse();
        assertThat(campaign.open(open)).isTrue();
        assertThat(campaign.open(close.minusMillis(1))).isTrue();
        assertThat(campaign.open(close)).isFalse();
        Campaign closed=new Campaign(campaign.id(),"L1",CampaignState.FERMEE,open,close,2,1,null,null,null);
        assertThat(closed.open(open)).isFalse();
    }

    @Test
    void versionHeaderIsRequiredAndExact() {
        match("\"v4\"",4);
        assertThatThrownBy(()->match(null,4)).isInstanceOfSatisfying(ApiFailure.class,
                error->assertThat(error.status.value()).isEqualTo(428));
        assertThatThrownBy(()->match("\"v3\"",4)).isInstanceOfSatisfying(ApiFailure.class,
                error->assertThat(error.status.value()).isEqualTo(412));
    }

    @Test
    void uploaderChecksActualContentAndConfiguredLimit() {
        var mismatch=new MockMultipartFile("file","claimed.pdf","application/pdf","not a PDF".getBytes());
        assertThatThrownBy(()->DocumentContent.read(mismatch)).isInstanceOfSatisfying(ApiFailure.class,
                error->assertThat(error.code).isEqualTo("DOCUMENT_NOT_ACCEPTED"));
        var oversized=new MockMultipartFile("file","large.pdf","application/pdf",new byte[5_242_881]);
        assertThatThrownBy(()->DocumentContent.read(oversized)).isInstanceOfSatisfying(ApiFailure.class,
                error->assertThat(error.status.value()).isEqualTo(413));
    }
}
