\set ON_ERROR_STOP on
\getenv reader_password READER_PASSWORD
BEGIN;
CREATE ROLE nl2sql_reader LOGIN PASSWORD :'reader_password' NOSUPERUSER NOBYPASSRLS;
ALTER ROLE nl2sql_reader SET default_transaction_read_only = on;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
CREATE TABLE musteriler (
  id integer PRIMARY KEY, tenant_id uuid NOT NULL, sehir text NOT NULL
);
CREATE TABLE satislar (
  id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  tenant_id uuid NOT NULL, musteri_id integer NOT NULL REFERENCES musteriler(id),
  tarih date NOT NULL, kategori text NOT NULL, tutar numeric(14,2) NOT NULL
);
INSERT INTO musteriler
SELECT i, CASE WHEN i <= 6 THEN '00000000-0000-0000-0000-000000000065'::uuid
               ELSE '00000000-0000-0000-0000-000000000066'::uuid END,
       (ARRAY['Ankara','İstanbul','Trabzon','İzmir','Bursa','Adana','Antalya'])[i]
FROM generate_series(1,7) AS i;
INSERT INTO satislar(tenant_id,musteri_id,tarih,kategori,tutar)
SELECT m.tenant_id, m.id, (date_trunc('month',CURRENT_DATE)- make_interval(months => n))::date,
       (ARRAY['Ofis','Elektronik','Mobilya'])[k], (13-n)*(m.id+3)*k*75.50
FROM musteriler m CROSS JOIN generate_series(0,11) AS n CROSS JOIN generate_series(1,3) AS k;
ALTER TABLE musteriler ENABLE ROW LEVEL SECURITY;
ALTER TABLE satislar ENABLE ROW LEVEL SECURITY;
CREATE POLICY company ON musteriler FOR SELECT TO nl2sql_reader
  USING (tenant_id = nullif(current_setting('app.tenant_id',true),'')::uuid);
CREATE POLICY company ON satislar FOR SELECT TO nl2sql_reader
  USING (tenant_id = nullif(current_setting('app.tenant_id',true),'')::uuid);
GRANT USAGE ON SCHEMA public TO nl2sql_reader;
GRANT SELECT ON musteriler,satislar TO nl2sql_reader;
COMMIT;
