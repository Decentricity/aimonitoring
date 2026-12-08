# Astronomy Shop demo - architecture reference

The OpenTelemetry Astronomy Shop demo runs as a set of Docker containers on a
single bridge network (172.18.0.0/16). Containers reach each other by DNS name,
never by IP. This document describes the shape of the system: what each
container is, which port it listens on, and how requests and telemetry flow.

## Entry point

- **frontend-proxy** (Envoy, :8080, admin :10000) is the only public entry point.
  It routes by URL prefix:
  - `/` -> frontend
  - `/loadgen/` -> load-generator
  - `/otlp-http/` -> otel-collector
  - `/jaeger/` -> jaeger
  - `/grafana/` -> grafana
  - `/feature` -> flagd-ui
  - `/flagservice/` -> flagd
  - `/images/` -> image-provider
  - `/telemetry/` -> telemetry-docs
  - `/opamp/` -> opamp-server

## Shop services

- **frontend** (Node.js, :8080) - renders the storefront UI.
- **checkout** (Go, :5050) - orchestrates an order: calls cart, currency,
  product-catalog, shipping, payment, email.
- **cart** (.NET, :7070) - stores carts in valkey-cart:6379.
- **payment** (Node.js, :50051) - simulates charging a card. Consults flagd:8013
  for the paymentFailure flag before charging.
- **shipping** (Go, :50050), **currency** (C++, :7001), **quote** (PHP, :8090),
  **email** (Ruby, :6060), **ad** (Java, :9555, own Prometheus metrics :9465),
  **recommendation** (Python, :9001), **product-catalog** (Go, :3550),
  **image-provider** (nginx, :8081).
- **astronomy-db** (PostgreSQL, :5432) - backs product-catalog.
- **valkey-cart** (Valkey/Redis, :6379) - backs cart.

## Support services

- **flagd** (:8013 OpenFeature, :8016 OFREP) - feature flags, including
  paymentFailure. **flagd-ui** (:4000) edits them.
- **load-generator** (Locust, :8089) - continuous synthetic shopper traffic.

## Telemetry pipeline

Every service is instrumented and exports OTLP to **otel-collector**
(:4317 gRPC, :4318 HTTP). The collector also scrapes: Docker stats via
/var/run/docker.sock, host metrics, nginx status (image-provider:8081),
Valkey (valkey-cart:6379), PostgreSQL (astronomy-db:5432), the ad service's
own Prometheus endpoint (ad:9465), and the frontend proxy via HTTP check.

The collector fans out:
- **traces** -> jaeger:4317 (in-memory storage, UI :16686)
- **metrics** -> prometheus:9090/api/v1/otlp (OTLP push, not scrape)
- **logs** -> opensearch:9200 (index otel-logs-YYYY-MM-DD)

**grafana** (:3000) is the only place all three signals meet: it queries
Jaeger (:16686), Prometheus (:9090) and OpenSearch (:9200) directly.
**opamp-server** (:4320) is the collector's OpAMP control plane.
**telemetry-docs** (:8000) serves the upstream demo documentation.

## Key labels on telemetry

- service_name, service_namespace=opentelemetry-demo, service_version
- http_route, http_request_method, http_response_status_code
- rpc_service, rpc_method, rpc_grpc_status_code
- container_name (on container_* metrics)

## Why it matters

Because metrics are pushed over OTLP, Prometheus shows no scrape targets for
the app services - a common source of confusion. The only scraped target is the
ad service's own metrics endpoint. Traces live in memory in Jaeger and are lost
on restart; logs and metrics persist in their volumes.
