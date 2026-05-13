-- Phase 1 FMCG analytics schema for PostgreSQL.
-- SAP B1 HANA remains the ERP source. These schemas are the reporting layer.

create schema if not exists master;
create schema if not exists sales;
create schema if not exists inventory;
create schema if not exists analytics;
create schema if not exists forecast;
create schema if not exists logs;

create table if not exists master.dim_channel (
  channel_id bigserial primary key,
  channel_code text not null unique,
  channel_name text not null
);

create table if not exists master.dim_region (
  region_id bigserial primary key,
  region_name text not null unique
);

create table if not exists master.dim_item (
  item_id bigserial primary key,
  company_key text not null,
  item_code text not null,
  item_name text not null,
  category_name text,
  brand_name text,
  active boolean not null default true,
  unique (company_key, item_code)
);

create table if not exists master.dim_customer (
  customer_id bigserial primary key,
  company_key text not null,
  card_code text not null,
  card_name text not null,
  channel_code text not null,
  region_name text,
  active boolean not null default true,
  unique (company_key, card_code)
);

create table if not exists sales.fact_sales (
  sales_id bigserial primary key,
  company_key text not null,
  doc_entry bigint not null,
  doc_num bigint,
  doc_date date not null,
  card_code text not null,
  item_code text not null,
  channel_code text not null,
  region_name text,
  warehouse_code text,
  quantity numeric(18, 4) not null default 0,
  gross_revenue numeric(18, 2) not null default 0,
  net_revenue numeric(18, 2) not null default 0,
  created_at timestamptz not null default now(),
  unique (company_key, doc_entry, item_code, warehouse_code)
);

create index if not exists fact_sales_date_idx on sales.fact_sales (doc_date);
create index if not exists fact_sales_channel_date_idx on sales.fact_sales (channel_code, doc_date);
create index if not exists fact_sales_region_idx on sales.fact_sales (region_name);
create index if not exists fact_sales_item_idx on sales.fact_sales (item_code);

create table if not exists inventory.fact_inventory (
  inventory_id bigserial primary key,
  company_key text not null,
  snapshot_date date not null,
  item_code text not null,
  warehouse_code text not null,
  on_hand numeric(18, 4) not null default 0,
  committed numeric(18, 4) not null default 0,
  ordered numeric(18, 4) not null default 0,
  inventory_value numeric(18, 2) not null default 0,
  unique (company_key, snapshot_date, item_code, warehouse_code)
);

create index if not exists fact_inventory_snapshot_idx on inventory.fact_inventory (snapshot_date);
create index if not exists fact_inventory_item_idx on inventory.fact_inventory (item_code);
create index if not exists fact_inventory_warehouse_idx on inventory.fact_inventory (warehouse_code);

create table if not exists analytics.sales_monthly_summary (
  company_key text not null,
  period_month date not null,
  channel_code text not null,
  region_name text,
  revenue numeric(18, 2) not null default 0,
  quantity numeric(18, 4) not null default 0,
  orders bigint not null default 0,
  customers bigint not null default 0,
  primary key (company_key, period_month, channel_code, region_name)
);

create table if not exists forecast.fact_forecast (
  forecast_id bigserial primary key,
  company_key text not null,
  forecast_month date not null,
  channel_code text,
  region_name text,
  item_code text,
  method text not null default 'moving_average',
  forecast_revenue numeric(18, 2) not null default 0,
  forecast_quantity numeric(18, 4) not null default 0,
  created_at timestamptz not null default now()
);

create index if not exists fact_forecast_month_idx on forecast.fact_forecast (forecast_month);
create index if not exists fact_forecast_channel_idx on forecast.fact_forecast (channel_code);

create table if not exists logs.sync_run (
  sync_run_id bigserial primary key,
  company_key text,
  module_name text not null,
  status text not null,
  watermark_value text,
  records_read bigint not null default 0,
  records_written bigint not null default 0,
  started_at timestamptz not null default now(),
  finished_at timestamptz,
  error_message text
);

create index if not exists sync_run_module_started_idx on logs.sync_run (module_name, started_at desc);
