# Architecture

- Containers : Docker & Docker Compose.
- Storage : SeaWeed FS 4.54.
- Database : PostgreSQL 18-trixie.
- Backend & ETL : Python.
- Frontend : TypeScript.

## Architecture Diagram

```mermaid
flowchart TD
    subgraph SOURCES["Authoritative Systems"]
        direction LR
        LDAP[(LDAP)]
        HR[(HR)]
        OTHER[(Other IS)]
    end

    SOURCES -->|Ingestion| BRONZE

    subgraph STORAGE["SeaweedFS — S3 Storage"]
        BRONZE["BRONZE<br/>Raw Source Snapshots"]
    end

    BRONZE -->|Parsing / Validation| NORMALIZED

    subgraph DB["PostgreSQL"]
        subgraph SILVER["SILVER"]
            NORMALIZED["Normalized Source Data"]
            MDM["MDM Core — Golden Records"]
            NORMALIZED -->|Matching / Consolidation| MDM
        end

        subgraph GOLD["GOLD — Data Products"]
            OP["Operational Gold<br/>Application-specific Projections"]
            AN["Analytical Gold<br/>Facts / Dimensions / KPIs"]
        end

        MDM -->|Projections| OP
        MDM -->|Aggregations| AN
    end

    OP --> CLIENT["Data Product Client App"]
    CLIENT -->|Manual Snapshot Download| APPS["Business Applications"]
    AN --> BI["BI / Reporting"]

    style BRONZE fill:#b8733315,stroke:#b87333
    style SILVER fill:#94a3b815,stroke:#94a3b8
    style GOLD fill:#eab30815,stroke:#ca8a04
    style MDM stroke:#16a34a,stroke-width:2px
```

## Architecture Overview

DATA FAN is a Master Data Management (MDM) platform that consolidates data from authoritative sources and distributes application-specific Data Products.

It follows a Medallion Architecture:

**Bronze (SeaweedFS):** Stores complete raw source snapshots for traceability and reprocessing. For the MVP, ingestion uses conditional S3 creates to preserve the content and provenance of previously written snapshots, including on key collisions. Direct writes with sufficient storage permissions remain possible. Storage-enforced immutability is deferred. [ADR 0003](adr/0003-immutabilite-applicative-snapshots-bruts.md)

**Silver (PostgreSQL):** Normalizes source data and builds canonical Golden Records through identity resolution, matching, and survivorship rules.

**Gold (PostgreSQL / Web App):** Exposes versioned Data Products derived from Golden Records, tailored for operational applications or analytics.

**Key design constraints:**
- Source systems remain authoritative; DATA FAN does not modify them.
- Golden Records are application-independent; Data Products are consumer-oriented projections.
- Applications receive Data Products as full Snapshots, downloaded by an authenticated person through the Data Product web app.
- Data quality, lineage, and security apply across all layers.
- Medallion layers are logical boundaries, not separate microservices.
