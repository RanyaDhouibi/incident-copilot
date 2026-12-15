from sqlalchemy import select
from sqlalchemy.orm import Session

from copilot.db.models import Service


class ServiceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_name(self, name: str) -> Service | None:
        return self.session.scalar(select(Service).where(Service.name == name))

    def get_or_create(self, name: str, team: str) -> Service:
        service = self.get_by_name(name)
        if service is None:
            service = Service(name=name, team=team)
            self.session.add(service)
            self.session.flush()
        return service
