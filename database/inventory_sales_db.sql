CREATE DATABASE IF NOT EXISTS inventory_sales_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;
USE inventory_sales_db;

CREATE TABLE IF NOT EXISTS users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(80) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('admin') NOT NULL DEFAULT 'admin',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS products (
    product_id INT AUTO_INCREMENT PRIMARY KEY,
    product_code VARCHAR(40) NOT NULL UNIQUE,
    brand VARCHAR(80) NOT NULL DEFAULT 'Other',
    name VARCHAR(120) NOT NULL,
    category VARCHAR(100) NOT NULL,
    description TEXT,
    unit_price DECIMAL(10,2) NOT NULL,
    quantity_in_stock INT NOT NULL DEFAULT 0,
    reorder_level INT NOT NULL DEFAULT 10,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_product_price CHECK (unit_price >= 0),
    CONSTRAINT chk_product_stock CHECK (quantity_in_stock >= 0),
    CONSTRAINT chk_reorder_level CHECK (reorder_level >= 0)
) ENGINE=InnoDB;

SET @brand_column_exists = (
    SELECT COUNT(*)
    FROM information_schema.columns
    WHERE table_schema = DATABASE()
      AND table_name = 'products'
      AND column_name = 'brand'
);
SET @brand_migration = IF(
    @brand_column_exists = 0,
    'ALTER TABLE products ADD COLUMN brand VARCHAR(80) NOT NULL DEFAULT ''Other'' AFTER product_code',
    'SELECT 1'
);
PREPARE brand_migration FROM @brand_migration;
EXECUTE brand_migration;
DEALLOCATE PREPARE brand_migration;

ALTER TABLE products ALTER COLUMN reorder_level SET DEFAULT 10;
UPDATE products SET reorder_level = 10 WHERE reorder_level <> 10;

CREATE TABLE IF NOT EXISTS sales (
    sale_id INT AUTO_INCREMENT PRIMARY KEY,
    sale_datetime DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    total_amount DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    amount_received DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    change_amount DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    status ENUM('completed', 'cancelled') NOT NULL DEFAULT 'completed',
    CONSTRAINT chk_sale_total CHECK (total_amount >= 0),
    INDEX idx_sales_datetime (sale_datetime)
) ENGINE=InnoDB;

SET @sales_amount_received_exists = (
    SELECT COUNT(*)
    FROM information_schema.columns
    WHERE table_schema = DATABASE()
      AND table_name = 'sales'
      AND column_name = 'amount_received'
);
SET @sales_amount_received_migration = IF(
    @sales_amount_received_exists = 0,
    'ALTER TABLE sales ADD COLUMN amount_received DECIMAL(12,2) NOT NULL DEFAULT 0.00 AFTER total_amount',
    'SELECT 1'
);
PREPARE sales_amount_received_migration FROM @sales_amount_received_migration;
EXECUTE sales_amount_received_migration;
DEALLOCATE PREPARE sales_amount_received_migration;

SET @sales_change_amount_exists = (
    SELECT COUNT(*)
    FROM information_schema.columns
    WHERE table_schema = DATABASE()
      AND table_name = 'sales'
      AND column_name = 'change_amount'
);
SET @sales_change_amount_migration = IF(
    @sales_change_amount_exists = 0,
    'ALTER TABLE sales ADD COLUMN change_amount DECIMAL(12,2) NOT NULL DEFAULT 0.00 AFTER amount_received',
    'SELECT 1'
);
PREPARE sales_change_amount_migration FROM @sales_change_amount_migration;
EXECUTE sales_change_amount_migration;
DEALLOCATE PREPARE sales_change_amount_migration;

SET @sales_amount_received_backfill = IF(
    @sales_amount_received_exists = 0,
    'UPDATE sales SET amount_received = total_amount',
    'SELECT 1'
);
PREPARE sales_amount_received_backfill FROM @sales_amount_received_backfill;
EXECUTE sales_amount_received_backfill;
DEALLOCATE PREPARE sales_amount_received_backfill;

SET @sales_change_amount_backfill = IF(
    @sales_change_amount_exists = 0,
    'UPDATE sales SET change_amount = 0.00',
    'SELECT 1'
);
PREPARE sales_change_amount_backfill FROM @sales_change_amount_backfill;
EXECUTE sales_change_amount_backfill;
DEALLOCATE PREPARE sales_change_amount_backfill;

CREATE TABLE IF NOT EXISTS sale_items (
    sale_item_id INT AUTO_INCREMENT PRIMARY KEY,
    sale_id INT NOT NULL,
    product_id INT NOT NULL,
    quantity INT NOT NULL,
    unit_price_at_sale DECIMAL(10,2) NOT NULL,
    line_subtotal DECIMAL(12,2) NOT NULL,
    CONSTRAINT fk_sale_items_sale FOREIGN KEY (sale_id)
        REFERENCES sales(sale_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_sale_items_product FOREIGN KEY (product_id)
        REFERENCES products(product_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT chk_sale_item_quantity CHECK (quantity > 0),
    CONSTRAINT chk_sale_item_price CHECK (unit_price_at_sale >= 0),
    CONSTRAINT chk_sale_item_subtotal CHECK (line_subtotal >= 0),
    INDEX idx_sale_items_sale (sale_id),
    INDEX idx_sale_items_product (product_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS stock_movements (
    movement_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    product_id INT NOT NULL,
    movement_type ENUM('initial', 'restock', 'sale', 'adjustment') NOT NULL,
    quantity INT NOT NULL,
    quantity_after INT NOT NULL,
    reference_sale_id INT NULL,
    notes VARCHAR(255) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_stock_movement_product FOREIGN KEY (product_id)
        REFERENCES products(product_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_stock_movement_sale FOREIGN KEY (reference_sale_id)
        REFERENCES sales(sale_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT chk_stock_movement_quantity CHECK (quantity <> 0),
    CONSTRAINT chk_stock_movement_after CHECK (quantity_after >= 0),
    INDEX idx_stock_movement_product_date (product_id, created_at)
) ENGINE=InnoDB;

SELECT 'Database ready' AS status;
