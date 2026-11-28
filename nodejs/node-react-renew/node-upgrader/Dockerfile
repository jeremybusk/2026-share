ARG TRIVY_IMAGE=aquasec/trivy:0.76.2
FROM ${TRIVY_IMAGE} AS scanner
FROM ubuntu:26.04
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl git bash python3 python3-click xz-utils make g++ \
    && rm -rf /var/lib/apt/lists/*
COPY --from=scanner /usr/local/bin/trivy /usr/local/bin/trivy
ARG NVM_SOURCE=https://github.com/nvm-sh/nvm.git
ARG NVM_TAG=v0.40.4
RUN git clone --depth 1 --branch "$NVM_TAG" "$NVM_SOURCE" /opt/nvm && rm -rf /opt/nvm/.git
