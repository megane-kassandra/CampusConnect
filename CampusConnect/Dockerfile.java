FROM maven:3.9.9-eclipse-temurin-17 AS build
ARG MODULE
WORKDIR /source
COPY ${MODULE}/pom.xml ./pom.xml
RUN mvn -B dependency:go-offline
COPY ${MODULE}/src ./src
RUN mvn -B -Dmaven.test.skip=true package && cp target/*.jar /service.jar

FROM eclipse-temurin:17-jre
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* && useradd --system --uid 10001 campus
COPY --from=build /service.jar /service.jar
USER 10001
ENTRYPOINT ["java", "-XX:MaxRAMPercentage=75.0", "-jar", "/service.jar"]
