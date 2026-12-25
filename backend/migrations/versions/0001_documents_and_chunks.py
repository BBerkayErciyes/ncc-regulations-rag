"""documents and chunks

Revision ID: 0001
Revises:
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute(
        """
        CREATE TABLE documents (
            id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            source_url       text NOT NULL UNIQUE,
            title            text NOT NULL,
            category         text NOT NULL,
            format           text NOT NULL CHECK (format IN ('html', 'pdf')),
            language         text NOT NULL CHECK (language IN ('en', 'tr')),
            content_hash     text NOT NULL,
            pipeline_version text NOT NULL,
            parse_warnings   text[] NOT NULL DEFAULT '{}',
            is_listed        boolean NOT NULL DEFAULT true,
            fetched_at       timestamptz NOT NULL,
            updated_at       timestamptz NOT NULL
        )
        """
    )
    op.execute(
        """
        COMMENT ON COLUMN documents.content_hash IS
            'sha256 of the extracted text, not of the raw page';
        COMMENT ON COLUMN documents.pipeline_version IS
            'parser, chunker and embedding settings that produced the chunks';
        COMMENT ON COLUMN documents.is_listed IS
            'false once the document disappears from the regulations list';
        COMMENT ON COLUMN documents.fetched_at IS 'last successful fetch';
        COMMENT ON COLUMN documents.updated_at IS 'last time the chunks were rebuilt';
        """
    )
    # language is repeated on chunks because a generated column cannot read another table.
    op.execute(
        """
        CREATE TABLE chunks (
            id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            document_id    bigint NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
            ordinal        integer NOT NULL,
            part           text,
            article_number text,
            article_title  text,
            clauses        text,
            language       text NOT NULL CHECK (language IN ('en', 'tr')),
            content        text NOT NULL,
            content_hash   text NOT NULL,
            embedding      vector(1024) NOT NULL,
            search_vector  tsvector NOT NULL GENERATED ALWAYS AS (
                to_tsvector(
                    CASE language
                        WHEN 'tr' THEN 'pg_catalog.turkish'::regconfig
                        ELSE 'pg_catalog.english'::regconfig
                    END,
                    coalesce(article_title, '') || ' ' || content
                )
            ) STORED,
            UNIQUE (document_id, ordinal)
        )
        """
    )
    op.execute("CREATE INDEX chunks_search_vector_idx ON chunks USING gin (search_vector)")
    op.execute(
        "CREATE INDEX chunks_embedding_idx ON chunks USING hnsw (embedding vector_cosine_ops)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE chunks")
    op.execute("DROP TABLE documents")
