package com.campusconnect.enrollment;

import java.time.Clock;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
class AppClock {
    @Bean
    Clock enrollmentClock() { return Clock.systemUTC(); }
}
