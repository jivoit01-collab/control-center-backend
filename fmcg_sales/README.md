# FMCG Sales Analytics - Phase 1

This module adds the Phase 1 executive FMCG sales dashboard to the existing Control Center backend. It is intentionally SAP-first and AI-ready, without chatbot, ML engine, recommendation, workflow, or notification features.

## Project Architecture

```text
SAP B1 HANA
  -> FMCG repository layer
  -> FMCG service layer
  -> Versioned REST APIs
  -> React executive dashboard

Future production data flow:
SAP B1 HANA
  -> Incremental ETL / sync engine
  -> PostgreSQL analytics schemas
  -> Cached backend APIs
  -> Frontend dashboard
```

## Backend Structure

```text
fmcg_sales/
  dtos.py                         Request/filter DTOs
  repositories.py                 SAP B1 HANA read queries
  services.py                     KPI, analytics, and forecast orchestration
  views.py                        REST handlers, cache boundary
  urls.py                         /api/fmcg and /api/fmcg/v1 routes
  management/commands/
    sync_fmcg_analytics.py        Phase 1 sync command placeholder
  sql/
    analytics_schema.sql          PostgreSQL analytics schema design
```

## Frontend Structure

```text
src/features/fmcg-sales/
  api.ts                          API client
  types.ts                        API contracts
  FmcgSalesDashboardView.tsx      Executive UI and dashboard tabs
```

## API Structure

Both non-versioned and versioned URLs are exposed:

```text
GET /api/fmcg/dashboard/
GET /api/fmcg/dashboard/executive/
GET /api/fmcg/dashboard/gt/
GET /api/fmcg/dashboard/mt/
GET /api/fmcg/dashboard/ecom/
GET /api/fmcg/dashboard/inventory/
GET /api/fmcg/dashboard/forecast/
GET /api/fmcg/architecture/

GET /api/fmcg/v1/dashboard/
GET /api/fmcg/v1/dashboard/executive/
...
```

Supported filters:

```text
company
date_from
date_to
channel
region
sku
```

## SAP Integration

Phase 1 reads live SAP B1 HANA tables:

- `OINV`, `INV1` for invoice sales
- `OCRD`, `OCRG` for customers and channel classification
- `OITM`, `OITB` for SKU and category details
- `OITW`, `OWHS` for warehouse stock
- `OSLP` for salesperson performance
- `OINM` for inventory movement

Channel classification is intentionally conservative:

- `GT` as default
- `MT` from customer group or customer names that indicate modern trade or chains
- `ECOMMERCE` from ecommerce customer/platform names

Future projects can map dedicated SAP custom fields without changing frontend contracts.

## Database Schema Design

The PostgreSQL analytics design lives in:

```text
fmcg_sales/sql/analytics_schema.sql
```

Schemas:

- `master`
- `sales`
- `inventory`
- `analytics`
- `forecast`
- `logs`

Core tables:

- `master.dim_channel`
- `master.dim_region`
- `master.dim_item`
- `master.dim_customer`
- `sales.fact_sales`
- `inventory.fact_inventory`
- `analytics.sales_monthly_summary`
- `forecast.fact_forecast`
- `logs.sync_run`

## SAP Sync Architecture

Recommended production ETL:

1. Maintain per-company watermarks by `DocEntry`, `DocDate`, and module.
2. Pull incremental SAP rows from HANA in bounded batches.
3. Upsert dimensions first, then fact tables.
4. Refresh aggregated reporting tables after fact writes.
5. Record each sync in `logs.sync_run`.
6. Cache dashboard payloads in Redis by company, date range, channel, region, and SKU.

Phase 1 includes the command shell:

```powershell
uv run --with-requirements requirements.txt python manage.py sync_fmcg_analytics --dry-run
```

## Dashboard Pages

- Executive Dashboard
- GT Dashboard
- MT Dashboard
- Ecommerce Dashboard
- Inventory Dashboard
- Sales Analytics
- Forecast Dashboard

## Reusable Components

Frontend components used by this dashboard:

- KPI cards
- Tabbed dashboard shells
- Reusable chart cards
- Reusable table panels
- Filter bar
- CSV export action

## Caching Strategy

Phase 1 uses Django cache with `FMCG_DASHBOARD_CACHE_SECONDS`.

Recommended production settings:

- Redis backend
- 5 minute KPI TTL
- 15 minute trend TTL
- Cache keys by company, date range, channel, region, and SKU
- Cache invalidation after ETL sync completion

## Forecast Strategy

Phase 1 uses basic moving averages:

- Next month sales
- Next month quantity
- SKU demand basis
- Region demand basis

No advanced ML is implemented in Phase 1.

## Implementation Order

1. SAP connection verification
2. Executive dashboard APIs
3. GT / MT / Ecommerce channel dashboards
4. Inventory movement dashboard
5. PostgreSQL analytics schema deployment
6. Incremental ETL sync implementation
7. Redis cache integration
8. Export refinements
9. AI prediction service integration in a later phase

