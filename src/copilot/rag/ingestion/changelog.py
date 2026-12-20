import re
from datetime import date

from copilot.rag.ingestion.chunking import PATH_SEPARATOR, ChunkDraft, chunk_markdown
from copilot.rag.ingestion.parsing import ParseError

ENTRY_TITLE = re.compile(r"^(\d{4}-\d{2}-\d{2}) (\S+) v(\S+)$")


def chunk_changelog(body: str) -> list[ChunkDraft]:
    """One chunk per release entry.

    The entry title holds the key facts (date, service, version) and the bullet
    list does not repeat them, so the title is copied into the text of the chunk.
    """
    drafts: list[ChunkDraft] = []
    for draft in chunk_markdown(body):
        title = draft.heading_path.split(PATH_SEPARATOR)[-1]
        match = ENTRY_TITLE.match(title)
        if match is None:
            raise ParseError(f"unexpected changelog entry title: {title!r}")
        release_date, service, version = match.groups()
        try:
            date.fromisoformat(release_date)
        except ValueError as exc:
            raise ParseError(f"invalid date in changelog entry: {title!r}") from exc
        drafts.append(
            ChunkDraft(
                heading_path=draft.heading_path,
                content=f"Release {service} v{version} ({release_date})\n{draft.content}",
                position=draft.position,
                meta={"service": service, "version": version, "release_date": release_date},
            )
        )
    return drafts
