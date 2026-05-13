# Control Tower Backend

Django backend for the Control Tower project.

The first implemented module is SAP Inventory. It is read-only and uses:

- Registered database connections for PostgreSQL, SAP HANA, and SQL Server
- SAP HANA for inventory reporting queries
- Local cache tables for the frontend inventory cockpit
- `.env` secret keys for database passwords
- A Django-native Realise Dashboard app migrated from the standalone FastAPI dashboard
- Employee Hierarchy APIs backed by the existing JSAPLIVE3 SQL Server `[Hie]` schema

## Run

```powershell
uv run --with-requirements requirements.txt python manage.py runserver 127.0.0.1:8001
```

## Useful endpoints

All `/api/*` application endpoints require the shared Control Center session except `/api/auth/*`.

```text
GET  /health/
GET  /api/sap/companies/
GET  /api/sap/health/
GET  /api/inventory/cache/summary/
GET  /api/inventory/dashboard/
GET  /api/inventory/dashboard/?company=jivo_oil_hanadb&source=cache
GET  /api/inventory/items/?company=jivo_oil_hanadb&page=1&page_size=25
GET  /api/inventory/items/?company=jivo_oil_hanadb&source=cache&page=1&page_size=25
GET  /api/inventory/items/{company}/{item_code}/
GET  /api/inventory/items/{company}/{item_code}/warehouses/
GET  /api/inventory/items/{company}/{item_code}/batches/
GET  /api/inventory/items/{company}/{item_code}/movements/
GET  /api/inventory/stock/?company=jivo_oil_hanadb&source=cache
GET  /api/inventory/batches/?company=jivo_oil_hanadb&source=cache
GET  /api/inventory/warehouses/?company=jivo_oil_hanadb
GET  /api/inventory/warehouses/{company}/{warehouse_code}/stock/
GET  /api/inventory/warehouses/{company}/{warehouse_code}/stock/?source=cache
GET  /api/inventory/movements/?company=jivo_oil_hanadb
GET  /api/inventory/movements/?company=jivo_oil_hanadb&source=cache
GET  /api/inventory/valuation/?company=jivo_oil_hanadb
GET  /api/inventory/valuation/?company=jivo_oil_hanadb&source=cache
GET  /api/inventory/aging/?company=jivo_oil_hanadb
GET  /api/inventory/aging/?company=jivo_oil_hanadb&source=cache
GET  /api/sync/sap/inventory/runs/
POST /api/sync/sap/inventory/run/
GET  /api/database-connections/
DELETE /api/database-connections/{key}/
POST /api/database-connections/{key}/health/
GET  /api/auth/session/
POST /api/auth/login/
POST /api/auth/logout/
GET  /api/employee-hierarchy/summary/
GET  /api/employee-hierarchy/tree/
GET  /api/employee-hierarchy/employees/?page_size=50
GET  /api/employee-hierarchy/employees/{employee_id}/
POST /api/employee-hierarchy/employees/
PATCH /api/employee-hierarchy/employees/{employee_id}/
DELETE /api/employee-hierarchy/employees/{employee_id}/
GET  /api/employee-hierarchy/departments/?include_sub_departments=true
GET  /api/employee-hierarchy/role-types/
GET  /api/employee-hierarchy/orphans/
GET  /realise-dashboard/
GET  /api/realise/health
POST /api/realise/sales-data
POST /api/realise/historical-realise
POST /api/realise/drill-down
GET  /api/realise/targets-v2?month=5&year=2026
POST /api/realise/save-targets-v2
```

Delete is allowed only for connections whose last health status is not healthy.

Company keys are derived from active SAP HANA database connection schemas. Current inventory key:

- `jivo_oil_hanadb`

The current implementation serves live read-only inventory data from SAP HANA and cache-first inventory tables for the frontend prototype.

## Inventory sync

Run a smoke sync:

```powershell
uv run --with-requirements requirements.txt python manage.py sync_sap_inventory --company jivo_oil_hanadb --section master --section stock --limit-stock 100
```

Run a movement/valuation/aging smoke sync:

```powershell
uv run --with-requirements requirements.txt python manage.py sync_sap_inventory --company jivo_oil_hanadb --section movements --section valuation --section aging --limit-movements 50 --limit-valuation 50 --limit-aging 50
```

Run all inventory sections for all companies:

```powershell
python manage.py sync_sap_inventory --section all
```

Trigger from the API in the background:

```text
POST /api/sync/sap/inventory/run/?company=jivo_oil_hanadb&section=master&section=stock
```

## Realise dashboard

Run migrations, then create a Control Center user. The same app login is used for inventory, database connections, and Realise Dashboard.

```powershell
uv run --with-requirements requirements.txt python manage.py migrate
uv run --with-requirements requirements.txt python manage.py create_control_center_user --username admin --password "strong-password" --staff
```

Open:

```text
http://127.0.0.1:5174/
```

Realise-specific access profiles are optional now. Use `set_realise_access_profile` only when an existing Control Center user should be limited to `COMMODITY` or `PREMIUM` report rows.

## Employee hierarchy

The Control Center Employee Hierarchy module uses the configured SQL Server connection key below and calls the existing `[Hie]` stored procedures in JSAPLIVE3. It does not create local hierarchy tables.

```env
EMPLOYEE_HIERARCHY_CONNECTION_KEY=jsaplive
```

Read access requires the shared Control Center login. Create, update, deactivate, and relationship actions require a staff/superuser Control Center account.
