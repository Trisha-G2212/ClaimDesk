"""Garage lookup for the filing flow (network membership drives M-8 cashless)."""
from sqlmodel import Session, select

from app.db.models import Garage
from app.schemas import GarageOut


def list_garages(session: Session, network: bool | None = None) -> list[GarageOut]:
    """All garages ordered by name; optionally filtered to network-only."""
    statement = select(Garage).order_by(Garage.name)
    if network is not None:
        statement = statement.where(Garage.network == network)
    return [GarageOut.model_validate(g) for g in session.exec(statement).all()]
