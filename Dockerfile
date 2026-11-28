ARG MAVEN_BASE=maven:3.9.11-eclipse-temurin-21
FROM ${MAVEN_BASE}

COPY java_patchgate_harness/fixtures/return-window/ /seed/
RUN cd /seed \
    && mvn -B -ntp -Dmaven.repo.local=/opt/m2 -Dmaven.test.failure.ignore=true test \
    && test -s target/surefire-reports/TEST-demo.ReturnWindowTest.xml \
    && chmod -R a+rX /opt/m2
COPY --chmod=0555 docker/test-entrypoint.sh /usr/local/bin/java-patchgate-harness-test
USER 1000:1000
ENTRYPOINT ["/usr/local/bin/java-patchgate-harness-test"]
