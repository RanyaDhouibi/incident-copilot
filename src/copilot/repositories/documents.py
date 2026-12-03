from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from copilot.db.models import Document, DocumentVersion


class DocumentRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_source_path(self, source_path: str) -> Document | None:
        return self.session.scalar(select(Document).where(Document.source_path == source_path))

    def get_or_create(
        self, source_path: str, doc_type: str, service_id: int | None = None
    ) -> Document:
        document = self.get_by_source_path(source_path)
        if document is None:
            document = Document(source_path=source_path, doc_type=doc_type, service_id=service_id)
            self.session.add(document)
            self.session.flush()
        return document

    def get_current_version(self, document_id: int) -> DocumentVersion | None:
        return self.session.scalar(
            select(DocumentVersion).where(
                DocumentVersion.document_id == document_id,
                DocumentVersion.is_current.is_(True),
            )
        )

    def add_version(
        self,
        document_id: int,
        content_hash: str,
        last_reviewed_at: datetime | None = None,
    ) -> tuple[DocumentVersion, bool]:
        """Rend courante la version correspondant à ce contenu.

        Retourne (version, created). created vaut False quand ce contenu
        existe déjà pour ce document : rien n'est à ré-ingérer.
        """
        existing = self.session.scalar(
            select(DocumentVersion).where(
                DocumentVersion.document_id == document_id,
                DocumentVersion.content_hash == content_hash,
            )
        )
        if existing is not None and existing.is_current:
            return existing, False

        # D'abord retirer le statut courant à l'ancienne version : l'index partiel
        # de la base interdit deux versions courantes en même temps.
        self.session.execute(
            update(DocumentVersion)
            .where(
                DocumentVersion.document_id == document_id,
                DocumentVersion.is_current.is_(True),
            )
            .values(is_current=False)
        )

        if existing is not None:
            # Retour à un contenu déjà connu : on le réactive, sans doublon.
            existing.is_current = True
            self.session.flush()
            return existing, False

        version = DocumentVersion(
            document_id=document_id,
            content_hash=content_hash,
            last_reviewed_at=last_reviewed_at,
            is_current=True,
        )
        self.session.add(version)
        self.session.flush()
        return version, True
