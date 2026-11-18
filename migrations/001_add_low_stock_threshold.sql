USE whatsapp_business_ai;

ALTER TABLE products
    ADD COLUMN low_stock_threshold INT NOT NULL DEFAULT 5,
    ADD CONSTRAINT chk_products_low_stock_threshold
        CHECK (low_stock_threshold >= 0);
