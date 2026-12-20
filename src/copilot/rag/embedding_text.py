def embedding_text(heading_path: str, content: str) -> str:
    """The text sent to the embedding model for one chunk: its title path, then its content.

    The path gives context that the content alone may lack ("Mitigation" means
    little without the symptom above it). Whether it helps will be measured in E4.
    """
    return f"{heading_path}\n{content}"
