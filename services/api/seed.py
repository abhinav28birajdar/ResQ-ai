"""Local workspaces are required selectors. Sample inventory is strictly opt-in."""

from sqlalchemy import select

from services.regions import REGIONS

from .common import workspace_key
from .database import LOCAL, transaction
from .schema_v1 import Audit, Movement, Organization, Stock, User

SEATS = {
    "citizen": "Citizen 1",
    "citizen2": "Citizen 2",
    "operator": "Control desk 1",
    "operator2": "Control desk 2",
    "responder": "Field team A",
    "responder2": "Field team B",
    "ngo": "Relief team A",
    "ngo2": "Relief team B",
    "admin": "Administrator",
    "researcher": "Research desk",
}


def initialize():
    if not LOCAL:
        return
    with transaction(write=True, system=True) as db:
        for region in REGIONS:
            for selector, display in SEATS.items():
                address_key = workspace_key(region, selector)
                if db.scalar(select(User.id).where(User.address_key == address_key)):
                    continue
                org = None
                if selector.startswith("ngo"):
                    org = Organization(region=region, name=f"{display} · {region}")
                    db.add(org)
                    db.flush()
                db.add(
                    User(
                        region=region,
                        name=display,
                        address_key=address_key,
                        role=selector.rstrip("2"),
                        approved=True,
                        demo=True,
                        org_id=org.id if org else None,
                    )
                )


def seed():
    if not LOCAL:
        raise RuntimeError("Exercise data is local only")
    with transaction(write=True, system=True) as db:
        for actor in db.scalars(
            select(User).where(User.demo, User.role == "ngo").with_for_update()
        ):
            target = f"demo:{actor.org_id}"
            if db.scalar(select(Audit.id).where(Audit.target == target)):
                continue
            for item, quantity in (("food", 20), ("medicine", 5), ("transport", 2)):
                if db.scalar(
                    select(Stock.id).where(
                        Stock.org_id == actor.org_id, Stock.item == item
                    )
                ):
                    continue
                stock = Stock(org_id=actor.org_id, item=item, quantity=quantity)
                db.add(stock)
                db.flush()
                db.add(
                    Movement(
                        stock_id=stock.id,
                        actor_id=actor.id,
                        action="seed",
                        delta=quantity,
                        committed_delta=0,
                        note="Local exercise",
                    )
                )
            db.add(
                Audit(
                    region=actor.region,
                    role="ngo",
                    actor_id=actor.id,
                    target=target,
                    action="seed",
                )
            )


if __name__ == "__main__":
    from .migrate import migrate

    migrate()
    seed()
    print("Exercise inventory initialized")
