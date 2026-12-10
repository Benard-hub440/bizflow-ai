"""MySQL operations for business knowledge documents."""

from mysql.connector import IntegrityError
from utils.database import get_connection


def create_document(business_id, filename, content_type, file_size, content_hash):
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute(
            """
            SELECT id, status FROM knowledge_documents
            WHERE business_id = %s AND content_sha256 = %s
            """,
            (business_id, content_hash),
        )
        existing = cursor.fetchone()
        if existing:
            if existing["status"] in ("ready", "processing"):
                raise ValueError("This document has already been uploaded.")
            else:
                doc_id = existing["id"]
                cursor.execute(
                    """
                    UPDATE knowledge_documents
                    SET filename = %s, content_type = %s, file_size = %s, status = 'pending', error_message = NULL
                    WHERE id = %s
                    """,
                    (filename, content_type, file_size, doc_id),
                )
                connection.commit()
                return doc_id

        cursor.execute(
            """
            INSERT INTO knowledge_documents
            (business_id, filename, content_type, file_size, content_sha256, status)
            VALUES (%s, %s, %s, %s, %s, 'pending')
            """,
            (business_id, filename, content_type, file_size, content_hash),
        )
        connection.commit()
        return cursor.lastrowid

    except IntegrityError as exc:
        connection.rollback()
        if exc.errno == 1062:
            raise ValueError("This document has already been uploaded.") from exc
        raise

    finally:
        cursor.close()
        connection.close()


def save_document_chunks(document_id, business_id, chunks):
    connection = get_connection()
    cursor = connection.cursor()

    try:
        records = [
            (document_id, business_id, item["chunk_index"], item["vector_id"])
            for item in chunks
        ]

        if records:
            cursor.executemany(
                """
                INSERT INTO knowledge_chunks
                (document_id, business_id, chunk_index, vector_id)
                VALUES (%s, %s, %s, %s)
                """,
                records,
            )

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()
        connection.close()


def update_document_status(document_id, status, error_message=None):
    if status not in {"pending", "processing", "ready", "failed"}:
        raise ValueError("Invalid document status.")

    connection = get_connection()
    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            UPDATE knowledge_documents
            SET status = %s, error_message = %s
            WHERE id = %s
            """,
            (status, error_message, document_id),
        )
        connection.commit()

    finally:
        cursor.close()
        connection.close()


def list_knowledge_documents(business_id):
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT id, business_id, filename, content_type, file_size, status, error_message, created_at
            FROM knowledge_documents
            WHERE business_id = %s
            ORDER BY created_at DESC
            """,
            (business_id,),
        )
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def get_knowledge_document(document_id, business_id):
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT id, business_id, filename, content_type, file_size, content_sha256, status, error_message, created_at
            FROM knowledge_documents
            WHERE id = %s AND business_id = %s
            """,
            (document_id, business_id),
        )
        return cursor.fetchone()
    finally:
        cursor.close()
        connection.close()


def get_document_vector_ids(document_id, business_id):
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT vector_id
            FROM knowledge_chunks
            WHERE document_id = %s AND business_id = %s
            """,
            (document_id, business_id),
        )
        return [row["vector_id"] for row in cursor.fetchall()]
    finally:
        cursor.close()
        connection.close()


def delete_document_record(document_id, business_id):
    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            DELETE FROM knowledge_documents
            WHERE id = %s AND business_id = %s
            """,
            (document_id, business_id),
        )
        connection.commit()
        return cursor.rowcount > 0
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()

