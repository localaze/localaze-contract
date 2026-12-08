package com.example.coffee;

import dev.sharpy.localaze.server.LocalazeFetchOutcome;
import dev.sharpy.localaze.spring.LocalazeConfigCustomizer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.context.annotation.Bean;

@SpringBootApplication
public class CoffeeApplication {

    private static final Logger log = LoggerFactory.getLogger("localaze");

    public static void main(String[] args) {
        SpringApplication.run(CoffeeApplication.class, args);
    }

    /** The starter logs every release it refuses, on the localaze logger. This logs the ones it takes. */
    @Bean
    LocalazeConfigCustomizer logTakenReleases() {
        return config -> config.onRefresh(status -> {
            if (status.outcome() == LocalazeFetchOutcome.APPLIED) {
                log.info("Took Localaze release {}", status.version());
            }
        });
    }
}
