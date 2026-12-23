ALTER TABLE orders
    ADD COLUMN status text NOT NULL,
    ADD COLUMN token uuid DEFAULT gen_random_uuid();

CREATE INDEX orders_status_idx ON orders (status);
