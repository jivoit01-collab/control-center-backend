# Realise Dashboard

This Django app ports the standalone `Realise-Dashboard` FastAPI app into Control Center.

## Source App Behavior

The source app provided:

- `REPORT_SALES_ANALYSIS` SAP HANA procedure reads.
- Sales grouping by `U_TYPE`, `U_Sub_Group`, month, and year.
- Product reclassification rules for selected premium products.
- Allowed oil/product subgroup filtering.
- Historical average realise calculations for 12m, 6m, 3m, and previous month.
- Drill-down by state, main group, chain, item, and customer.
- Raw CSV export from the most recent fetch.
- Legacy target storage from `targets.json`.
- Monthly target storage through Supabase endpoints.
- Access roles: full Control Center users, plus optional premium or commodity row filters.

## Control Center Implementation

The Control Center version uses:

- The shared Control Center Django auth session for login.
- Optional `RealiseAccessProfile` records for role labels, product type filters, and report-specific edit access.
- Local Django models for default targets, monthly targets, and target audit logs.
- Existing `database_connections` for SAP HANA access instead of hardcoded credentials.
- A Django template copied from the source dashboard and repointed to `/api/realise`.

## URLs

```text
GET  /realise-dashboard/
GET  /api/auth/session/
POST /api/auth/login/
POST /api/auth/logout/
GET  /api/realise/session
GET  /api/realise/health
POST /api/realise/sales-data
POST /api/realise/historical-realise
POST /api/realise/drill-down
GET  /api/realise/export-raw-csv
GET  /api/realise/targets
POST /api/realise/save-targets
GET  /api/realise/targets-v2?month=5&year=2026
POST /api/realise/save-targets-v2
POST /api/realise/migrate-targets
```

## Settings

Optional `.env` settings:

```env
REALISE_DASHBOARD_CONNECTION_KEY=jivooilhanadb
REALISE_DASHBOARD_SCHEMA=JIVO_OIL_HANADB
REALISE_DASHBOARD_EDIT_PIN=change-me
```

## Create Users

Create the shared Control Center login:

```powershell
uv run --with-requirements requirements.txt python manage.py create_control_center_user --username admin --password "strong-password" --staff
```

Staff users can edit Realise targets after PIN verification. Non-staff users can view the dashboard.

Optional commodity-only profile:

```powershell
uv run --with-requirements requirements.txt python manage.py set_realise_access_profile --username commodity --role viewer --type-filter COMMODITY --display-name "Commodity Team"
```

Optional premium-only profile:

```powershell
uv run --with-requirements requirements.txt python manage.py set_realise_access_profile --username premium --role viewer --type-filter PREMIUM --display-name "Premium Team"
```

## Validation

```powershell
uv run --with-requirements requirements.txt python manage.py check
uv run --with-requirements requirements.txt python manage.py test core realise_dashboard
```
