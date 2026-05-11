# Control Tower Backend

Django backend for the Control Tower project.

The first implemented module is SAP Inventory. It is read-only and uses:

- Registered database connections for PostgreSQL, SAP HANA, and SQL Server
- SAP HANA for inventory reporting queries
- Local cache tables for the frontend inventory cockpit
- `.env` secret keys for database passwords

## Run

```powershell
uv run --with-requirements requirements.txt python manage.py runserver 127.0.0.1:8001
```

## Useful endpoints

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
