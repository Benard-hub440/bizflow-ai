
USE whatsapp_business_ai;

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
