SET lock_timeout = '5s';

ALTER TABLE orders
    ADD COLUMN status text NOT NULL DEFAULT 'new',
    ADD COLUMN token uuid;

ALTER TABLE orders ALTER COLUMN token SET DEFAULT gen_random_uuid();

CREATE INDEX CONCURRENTLY orders_status_idx ON orders (status);

-- schemaguard:ignore SG001 -- not read since the previous release
ALTER TABLE orders DROP COLUMN total;
