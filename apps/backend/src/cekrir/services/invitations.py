from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from cekrir.db.model import (
    CameraDevice,
    CctvCamera,
    EspDevice,
    FcmDevice,
    FcmDeviceLocation,
    InstallationOrder,
    Location,
    LocationMember,
    Notification,
    Shipment,
    User,
)
from cekrir.db.model.location_device import LocationInvitation as Invite
from cekrir.db.repository import UserRepository
from cekrir.services.location_management import _owned_location


class MoveBlocked(Exception):
    pass


class InviteNotFound(Exception):
    pass


def lock_email(session: Session, email: str) -> None:
    # Serialize first verification with invitations to an email that has no user row yet.
    session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(email, 0))))


def pending(email: str):
    return (
        select(Invite)
        .join(Location, Location.id == Invite.location_id)
        .where(
            Invite.email == email,
            Invite.accepted_by.is_(None),
            Invite.expires_at > func.now(),
            Invite.inviter_id == Location.admin_user_id,
        )
    )


def create(session: Session, owner: UUID, location_id: UUID, email: str):
    lock_email(session, email)
    inviter = locked_user(session, owner)
    _owned_location(session, location_id, owner, for_update=True)
    if inviter.email == email:
        raise MoveBlocked("You already own this location")
    expires = datetime.now(UTC) + timedelta(days=7)
    stmt = insert(Invite).values(
        location_id=location_id, inviter_id=owner, email=email, expires_at=expires
    )
    invite_id = session.scalar(
        stmt.on_conflict_do_update(
            index_elements=[Invite.location_id, Invite.email],
            set_={"id": uuid4(), "expires_at": expires, "accepted_by": None, "inviter_id": owner},
        ).returning(Invite.id)
    )
    session.commit()
    return {"id": invite_id, "location_id": location_id, "expires_at": expires}


def revoke(session: Session, owner: UUID, location_id: UUID, invite_id: UUID):
    _owned_location(session, location_id, owner, for_update=True)
    session.execute(
        delete(Invite).where(
            Invite.id == invite_id, Invite.location_id == location_id, Invite.accepted_by.is_(None)
        )
    )
    session.commit()


def locked_user(session: Session, user_id: UUID) -> User:
    return session.scalar(
        select(User)
        .where(User.id == user_id)
        .with_for_update(of=User)
        .execution_options(populate_existing=True)
    )


def removable(session: Session, location: Location) -> bool:
    if not location.personal:
        return False
    loc = location.id
    # The automatically allocated ESP is disposable only before provisioning.
    configured = (
        select(EspDevice)
        .where(
            EspDevice.location_id == loc,
            or_(EspDevice.credential_hash.is_not(None), EspDevice.last_seen_at.is_not(None)),
        )
        .exists()
    )
    refs = [
        select(model).where(model.location_id == loc).exists()
        for model in (
            CameraDevice,
            CctvCamera,
            LocationMember,
            InstallationOrder,
            Invite,
            Notification,
        )
    ]
    shipments = (
        select(Shipment)
        .where(or_(Shipment.location_id == loc, Shipment.photo_location_id == loc))
        .exists()
    )
    return not session.scalar(select(or_(configured, shipments, *refs)))


def preview(session: Session, user_id: UUID):
    user = session.get(User, user_id)
    owned = session.scalars(select(Location).where(Location.admin_user_id == user_id)).all()
    return {
        "owned_locations": [
            {"id": loc.id, "name": loc.name, "can_remove": removable(session, loc)} for loc in owned
        ],
        "memberships_to_replace": list(
            session.scalars(
                select(LocationMember.location_id).where(LocationMember.user_id == user_id)
            )
        ),
        "invitations": [
            {
                "id": inv.id,
                "location_id": inv.location_id,
                "location_name": name,
                "inviter_email": inviter_email,
                "expires_at": inv.expires_at,
            }
            for inv, name, inviter_email in session.execute(
                pending(user.email)
                .join(User, User.id == Invite.inviter_id)
                .add_columns(Location.name, User.email)
            )
        ],
    }


def accept(session: Session, user_id: UUID, invite_id: UUID):
    user = locked_user(session, user_id)
    invite = session.get(Invite, invite_id)
    if not invite or invite.email != user.email or not user.email_verified_at or not user.is_active:
        raise InviteNotFound()
    # Lock the source and destination before checking ownership and dependent rows.
    locations = session.scalars(
        select(Location)
        .where(or_(Location.admin_user_id == user_id, Location.id == invite.location_id))
        .order_by(Location.id)
        .with_for_update()
    ).all()
    target = next((loc for loc in locations if loc.id == invite.location_id), None)
    invite = session.scalar(
        select(Invite)
        .where(Invite.id == invite_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not invite or not target or target.admin_user_id != invite.inviter_id:
        raise InviteNotFound()
    if invite.accepted_by == user_id and session.get(LocationMember, (target.id, user_id)):
        return target.id
    if invite.accepted_by or invite.expires_at <= datetime.now(UTC):
        raise InviteNotFound()
    owned = [loc for loc in locations if loc.admin_user_id == user_id]
    if any(not removable(session, loc) for loc in owned):
        raise MoveBlocked("Transfer or archive the existing location before joining")
    for loc in owned:
        session.delete(loc)
    session.flush()
    session.execute(
        delete(FcmDeviceLocation).where(
            FcmDeviceLocation.location_id != target.id,
            FcmDeviceLocation.device_id.in_(
                select(FcmDevice.id).where(FcmDevice.user_id == user_id)
            ),
        )
    )
    session.execute(delete(LocationMember).where(LocationMember.user_id == user_id))
    user.platform_admin = False
    user.role_record = UserRepository(session).role_by_code("member")
    session.add(LocationMember(user_id=user_id, location_id=target.id))
    invite.accepted_by = user_id
    session.flush()
    return target.id
