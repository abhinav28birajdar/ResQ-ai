"""Inventory, approval and demand accounting with pessimistic write locks."""

from typing import Literal

from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import select

from services.intelligence.planning import plan, validate

from .common import (
    DB,
    Actor,
    Form,
    Label,
    Message,
    Positive,
    audit,
    fields,
    notify,
    permit,
    replay,
    require,
)
from .community import organizations
from .reports import get_report
from .schema_v1 import (
    Allocation,
    Movement,
    Organization,
    Reservation,
    Stock,
    SupplyRequest,
    User,
)

router = APIRouter()
STOCK = "id org_id item quantity committed travel_minutes capacity compatible_with"
DEMAND = "id org_id report_id item quantity status accessible committed delivered max_minutes capacity created_at"
RESERVATION = "id stock_id request_id quantity status created_at"
MOVEMENT = "id stock_id action delta committed_delta note created_at"


def item_scope(actor):
    orgs = select(Organization.id).where(Organization.region == actor.region)
    if actor.role == "ngo":
        orgs = orgs.where(Organization.id == actor.org_id)
    return select(Stock).where(Stock.org_id.in_(orgs))


def demand_scope(actor):
    stmt = select(SupplyRequest).where(SupplyRequest.region == actor.region)
    if actor.role == "ngo":
        stmt = stmt.where(
            SupplyRequest.org_id == actor.org_id, SupplyRequest.status != "pending"
        )
    if actor.role == "responder":
        stmt = stmt.where(SupplyRequest.actor_id == actor.id)
    return stmt


def demand_view(r, actor):
    row = fields(r, DEMAND)
    if actor.role == "ngo":
        row["report_id"] = None
    return row


@router.get("/relief")
def relief(db: DB, actor: Actor):
    permit(actor, "operator", "ngo", "responder")
    requests = [
        demand_view(r, actor)
        for r in db.scalars(demand_scope(actor).order_by(SupplyRequest.id.desc()))
    ]
    data = {
        "organizations": organizations(db, actor),
        "requests": requests,
        "stock": [],
        "reservations": [],
        "movements": [],
    }
    if actor.role != "responder":
        stmt = item_scope(actor)
        ids = stmt.with_only_columns(Stock.id)
        data["stock"] = [
            fields(row, STOCK)
            for row in db.scalars(stmt.order_by(Stock.item, Stock.org_id))
        ]
        data["reservations"] = [
            fields(row, RESERVATION)
            for row in db.scalars(
                select(Reservation)
                .where(Reservation.stock_id.in_(ids))
                .order_by(Reservation.id.desc())
            )
        ]
        data["movements"] = [
            fields(row, MOVEMENT)
            for row in db.scalars(
                select(Movement)
                .where(Movement.stock_id.in_(ids))
                .order_by(Movement.id.desc())
                .limit(250)
            )
        ]
    return data


@router.get("/plan")
def proposal(db: DB, actor: Actor):
    permit(actor, "operator", "ngo")
    items = db.scalars(item_scope(actor)).all()
    requests = db.scalars(
        demand_scope(actor).where(SupplyRequest.status.in_(["approved", "partial"]))
    ).all()
    require(
        len(items) * len(requests) <= 100_000,
        "Plan exceeds the local solver limit",
        422,
    )
    return plan(
        [fields(s, STOCK) for s in items], [demand_view(r, actor) for r in requests]
    )


class StockChange(Form):
    item: Label
    delta: int = Field(ge=-(10**8), le=10**8, strict=True)
    note: Message
    travel_minutes: int | None = Field(None, ge=0, le=100000)
    capacity: Positive | None = None
    compatible_with: list[Label] | None = Field(None, max_length=40)


class Demand(Form):
    org_id: Positive
    report_id: Positive | None = None
    item: Label
    quantity: Positive
    max_minutes: Positive = 1440
    capacity: Positive | None = None


class Approval(Form):
    accessible: bool
    note: Message


class Reserve(Form):
    request_id: Positive
    stock_id: Positive
    quantity: Positive
    note: Message


class Finalize(Form):
    action: Literal["deliver", "release"]
    note: Message


def move(db, actor, stock, action, delta, committed_delta, note):
    stock.quantity += delta
    stock.committed += committed_delta
    require(
        0 <= stock.committed <= stock.quantity <= 10**9,
        "Reconciliation would violate stock limits",
        409,
    )
    db.add(
        Movement(
            stock_id=stock.id,
            actor_id=actor.id,
            action=action,
            delta=delta,
            committed_delta=committed_delta,
            note=note,
        )
    )
    audit(
        db, actor, action, f"stock:{stock.id}", delta=delta, commitment=committed_delta
    )


@router.post("/stock")
def adjust(body: StockChange, db: DB, actor: Actor):
    permit(actor, "ngo")

    def save():
        item = body.item.casefold()
        stock = db.scalar(item_scope(actor).where(Stock.item == item).with_for_update())
        if not stock:
            require(body.delta > 0, "Start stock with a positive pledge", 422)
            stock = Stock(item=item, org_id=actor.org_id)
            db.add(stock)
            db.flush()
        for name in ("capacity", "travel_minutes", "compatible_with"):
            if name in body.model_fields_set and (
                getattr(body, name) is not None or name == "capacity"
            ):
                setattr(stock, name, getattr(body, name))
        move(
            db,
            actor,
            stock,
            "pledge" if body.delta > 0 else "reconcile",
            body.delta,
            0,
            body.note,
        )
        return fields(stock, STOCK)

    return replay(db, actor, body, save, mandatory=True)


@router.post("/requests")
def request(body: Demand, db: DB, actor: Actor):
    permit(actor, "operator", "responder")

    def save():
        require(
            db.scalar(
                select(Organization.id).where(
                    Organization.id == body.org_id, Organization.region == actor.region
                )
            ),
            "Organization unavailable",
            404,
        )
        if body.report_id:
            report = get_report(db, actor, body.report_id, lock=True)
            require(
                report.status not in {"cancelled", "resolved"}, "Report closed", 409
            )
        demand = SupplyRequest(
            region=actor.region,
            actor_id=actor.id,
            status="pending",
            **body.model_dump(),
        )
        demand.item = demand.item.casefold()
        db.add(demand)
        db.flush()
        for uid in db.scalars(
            select(User.id).where(
                User.role == "operator", User.region == actor.region, User.approved
            )
        ):
            notify(db, uid, "A drill resource request awaits approval")
        audit(db, actor, "request", f"request:{demand.id}", quantity=demand.quantity)
        return fields(demand, DEMAND)

    return replay(db, actor, body, save, mandatory=True)


@router.post("/requests/{request_id}/approve")
def approve(request_id: int, body: Approval, db: DB, actor: Actor):
    permit(actor, "operator")

    def save():
        demand = db.scalar(
            demand_scope(actor).where(SupplyRequest.id == request_id).with_for_update()
        )
        require(demand, "Request unavailable", 404)
        require(
            demand.status in {"pending", "approved"} and not demand.committed,
            "Request already in use",
            409,
        )
        demand.accessible = body.accessible
        demand.status = "approved"
        audit(
            db,
            actor,
            "approve",
            f"request:{demand.id}",
            accessible=body.accessible,
            note=body.note,
        )
        for uid in db.scalars(
            select(User.id).where(User.org_id == demand.org_id, User.approved)
        ):
            notify(db, uid, "A new drill resource request has been approved")
        return fields(demand, DEMAND)

    return replay(db, actor, body, save)


def stock_and_request(db, actor, request_id, stock_id):
    demand = db.scalar(
        demand_scope(actor).where(SupplyRequest.id == request_id).with_for_update()
    )
    stock = db.scalar(item_scope(actor).where(Stock.id == stock_id).with_for_update())
    require(demand and stock, "Stock or request unavailable", 404)
    return stock, demand


def update_status(demand):
    if demand.delivered == demand.quantity:
        demand.status = "delivered"
    elif demand.delivered + demand.committed == demand.quantity:
        demand.status = "reserved"
    elif demand.committed or demand.delivered:
        demand.status = "partial"
    else:
        demand.status = "approved"


@router.post("/reservations")
def commit(body: Reserve, db: DB, actor: Actor):
    permit(actor, "ngo", "operator")

    def save():
        stock, demand = stock_and_request(db, actor, body.request_id, body.stock_id)
        reason = validate(fields(demand, DEMAND), fields(stock, STOCK), body.quantity)
        require(not reason, reason, 409)
        move(db, actor, stock, "reserve", 0, body.quantity, body.note)
        demand.committed += body.quantity
        update_status(demand)
        reservation = Reservation(
            actor_id=actor.id,
            stock_id=stock.id,
            request_id=demand.id,
            quantity=body.quantity,
            status="reserved",
        )
        db.add(reservation)
        db.flush()
        notify(db, demand.actor_id, "Drill resources reserved")
        return fields(reservation, RESERVATION)

    return replay(db, actor, body, save, mandatory=True)


@router.post("/reservations/{reservation_id}/actions")
def finalize(reservation_id: int, body: Finalize, db: DB, actor: Actor):
    permit(actor, "ngo", "operator")

    def save():
        item = db.scalar(
            select(Reservation)
            .where(
                Reservation.id == reservation_id,
                Reservation.stock_id.in_(item_scope(actor).with_only_columns(Stock.id)),
            )
            .with_for_update()
        )
        require(item, "Reservation unavailable", 404)
        require(item.status == "reserved", "Reservation already processed", 409)
        stock, demand = stock_and_request(db, actor, item.request_id, item.stock_id)
        qty = item.quantity
        demand.committed -= qty
        if body.action == "deliver":
            item.status = "delivered"
            demand.delivered += qty
            db.add(Allocation(reservation_id=item.id, quantity=qty, actor_id=actor.id))
        else:
            item.status = "released"
        move(
            db,
            actor,
            stock,
            body.action,
            -qty if body.action == "deliver" else 0,
            -qty,
            body.note,
        )
        update_status(demand)
        notify(db, demand.actor_id, f"Drill resources {item.status}")
        return fields(item, RESERVATION)

    return replay(db, actor, body, save, mandatory=True)
