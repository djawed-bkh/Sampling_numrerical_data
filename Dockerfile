FROM maven:3.9-eclipse-temurin-17 AS java-build
WORKDIR /build
RUN apt-get update && apt-get install -y --no-install-recommends git python3 \
    && rm -rf /var/lib/apt/lists/*
COPY sampler-cli/ sampler-cli/
RUN sh sampler-cli/fetch_upstream.sh && mvn -B -f sampler-cli/pom.xml package

FROM python:3.12-slim-bookworm
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends openjdk-17-jre-headless \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 1000 sampler
ENV PYTHONUNBUFFERED=1 SAMPLER_JAR=/app/sampler-cli.jar
COPY pyproject.toml ./
COPY backend/ backend/
RUN pip install --no-cache-dir .
COPY --from=java-build /build/sampler-cli/target/sampler-cli.jar ./
COPY frontend/ frontend/
COPY .streamlit/ .streamlit/
COPY examples/ examples/
COPY scripts/ scripts/
USER sampler
EXPOSE 7860
CMD ["sh", "scripts/serve.sh"]
