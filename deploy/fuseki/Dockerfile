ARG JAVA_VERSION=21
ARG ALPINE_VERSION=3.21.2
ARG JENA_VERSION=""
ARG FUSEKI_DIR=/fuseki
ARG FUSEKI_JAR=jena-fuseki-server-${JENA_VERSION}.jar
ARG JAVA_MINIMAL=/opt/java-minimal
FROM eclipse-temurin:${JAVA_VERSION}-alpine AS base
ARG JAVA_MINIMAL JENA_VERSION FUSEKI_DIR FUSEKI_JAR
ARG REPO=https://repo1.maven.org/maven2
ARG JAR_URL=${REPO}/org/apache/jena/jena-fuseki-server/${JENA_VERSION}/${FUSEKI_JAR}
RUN [ "${JENA_VERSION}" != "" ] || { echo 'Set JENA_VERSION'; exit 1; }
RUN apk add --no-cache curl binutils
WORKDIR $FUSEKI_DIR
COPY download.sh .
RUN chmod a+x download.sh && ./download.sh --chksum sha1 "$JAR_URL"
ARG JDEPS_EXTRA="jdk.crypto.cryptoki,jdk.crypto.ec"
RUN JDEPS="$(jdeps --multi-release base --print-module-deps --ignore-missing-deps ${FUSEKI_JAR})" && \
    jlink --compress 2 --strip-debug --no-header-files --no-man-pages --output "${JAVA_MINIMAL}" --add-modules "${JDEPS},${JDEPS_EXTRA}"
COPY entrypoint.sh log4j2.properties ./
FROM alpine:${ALPINE_VERSION}
ARG JENA_VERSION JAVA_MINIMAL FUSEKI_DIR FUSEKI_JAR
COPY --from=base /opt/java-minimal /opt/java-minimal
COPY --from=base /fuseki /fuseki
WORKDIR $FUSEKI_DIR
RUN addgroup -g 1000 fuseki && adduser fuseki -G fuseki -s /bin/ash -u 1000 -H -D && \
    mkdir -p logs databases && chown -R fuseki:fuseki /fuseki && chmod a+x entrypoint.sh
USER fuseki
ENV JAVA_HOME=${JAVA_MINIMAL} JAVA_OPTIONS="-Xmx1024m -Xms256m" JENA_VERSION=${JENA_VERSION} FUSEKI_JAR=${FUSEKI_JAR} FUSEKI_DIR=${FUSEKI_DIR}
EXPOSE 3030
ENTRYPOINT ["./entrypoint.sh"]
CMD []
