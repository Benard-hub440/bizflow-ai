CREATE DATABASE IF NOT EXISTS whatsapp_business_ai;
USE whatsapp_business_ai;

CREATE TABLE IF NOT EXISTS businesses (
    id INT AUTO_INCREMENT PRIMARY KEY,
    business_name VARCHAR(255) NOT NULL,
    whatsapp_number VARCHAR(64) NOT NULL UNIQUE,
    phone VARCHAR(64) NULL,
    email VARCHAR(255) NULL,
    address TEXT NULL,
    system_prompt TEXT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS products (
    id INT AUTO_INCREMENT PRIMARY KEY,
    business_id INT NOT NULL,
    name VARCHAR(255) NOT NULL,
    category VARCHAR(255) NULL,
    price DECIMAL(12, 2) NOT NULL,
    currency VARCHAR(8) NOT NULL DEFAULT 'KES',
    stock INT NOT NULL DEFAULT 0,
    low_stock_threshold INT NOT NULL DEFAULT 5,
    unit VARCHAR(64) NOT NULL DEFAULT 'Piece',
    description TEXT NULL,
    available BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_products_business FOREIGN KEY (business_id) REFERENCES businesses(id),
    CONSTRAINT uq_products_business_name UNIQUE (business_id, name),
    CONSTRAINT chk_products_stock CHECK (stock >= 0),
    CONSTRAINT chk_products_low_stock_threshold CHECK (low_stock_threshold >= 0),
    CONSTRAINT chk_products_price CHECK (price >= 0)
);

CREATE TABLE IF NOT EXISTS customers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    business_id INT NOT NULL,
    phone VARCHAR(64) NOT NULL,
    customer_name VARCHAR(255) NULL,
    email VARCHAR(255) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_customers_business FOREIGN KEY (business_id) REFERENCES businesses(id),
    CONSTRAINT uq_customers_business_phone UNIQUE (business_id, phone)
);

CREATE TABLE IF NOT EXISTS conversations (
    id INT AUTO_INCREMENT PRIMARY KEY,
    business_id INT NOT NULL,
    customer_id INT NOT NULL,
    role ENUM('user', 'assistant') NOT NULL,
    message TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_conversations_business FOREIGN KEY (business_id) REFERENCES businesses(id),
    CONSTRAINT fk_conversations_customer FOREIGN KEY (customer_id) REFERENCES customers(id),
    INDEX ix_conversations_history (business_id, customer_id, id)
);

CREATE TABLE IF NOT EXISTS orders (
    id INT AUTO_INCREMENT PRIMARY KEY,
    business_id INT NOT NULL,
    customer_id INT NOT NULL,
    product_id INT NOT NULL,
    quantity INT NOT NULL,
    unit_price DECIMAL(12, 2) NOT NULL,
    total_price DECIMAL(12, 2) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    ordered_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_orders_business FOREIGN KEY (business_id) REFERENCES businesses(id),
    CONSTRAINT fk_orders_customer FOREIGN KEY (customer_id) REFERENCES customers(id),
    CONSTRAINT fk_orders_product FOREIGN KEY (product_id) REFERENCES products(id),
    CONSTRAINT chk_orders_quantity CHECK (quantity > 0)
);

CREATE TABLE IF NOT EXISTS inbound_messages (
    id INT AUTO_INCREMENT PRIMARY KEY,
    business_id INT NOT NULL,
    message_sid VARCHAR(64) NOT NULL,
    reply TEXT NULL,
    received_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP NULL,
    CONSTRAINT fk_inbound_messages_business FOREIGN KEY (business_id) REFERENCES businesses(id),
    CONSTRAINT uq_inbound_messages_business_sid UNIQUE (business_id, message_sid)
);

CREATE TABLE IF NOT EXISTS knowledge_documents (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    business_id INT NOT NULL,
    filename VARCHAR(255) NOT NULL,
    content_type VARCHAR(100) NULL,
    file_size BIGINT NOT NULL,
    content_sha256 CHAR(64) NOT NULL,
    status ENUM('pending', 'processing', 'ready', 'failed')
        NOT NULL DEFAULT 'pending',
    error_message TEXT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,

    CONSTRAINT fk_knowledge_documents_business
        FOREIGN KEY (business_id) REFERENCES businesses(id),

    CONSTRAINT uq_knowledge_document_hash
        UNIQUE (business_id, content_sha256),

    CONSTRAINT uq_knowledge_document_id_business
        UNIQUE (id, business_id),

    INDEX ix_knowledge_documents_business
        (business_id, status)
);

CREATE TABLE IF NOT EXISTS knowledge_chunks (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    document_id BIGINT NOT NULL,
    business_id INT NOT NULL,
    chunk_index INT NOT NULL,
    vector_id VARCHAR(100) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_knowledge_chunks_document
        FOREIGN KEY (document_id, business_id)
        REFERENCES knowledge_documents(id, business_id)
        ON DELETE CASCADE,

    CONSTRAINT uq_knowledge_chunk_position
        UNIQUE (document_id, chunk_index),

    CONSTRAINT uq_knowledge_chunk_vector
        UNIQUE (vector_id),

    INDEX ix_knowledge_chunks_business
        (business_id, document_id)
);

