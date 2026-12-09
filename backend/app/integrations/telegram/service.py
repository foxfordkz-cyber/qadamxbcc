import hashlib
import secrets
import uuid
from datetime import datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import utcnow
from app.db.locks import serialized_identity
from app.integrations.audit import record
from app.integrations.config import IntegrationSettings
from app.integrations.errors import IntegrationError
from app.integrations.models import ContactNotification, FamilyNotice, TrustedContact
from app.integrations.telegram import family
from app.integrations.telegram.schemas import (
    ContactOut,
    ContactPreferences,
    ContactsOut,
    ContactState,
    InvitationOut,
    InviteRequest,
    NotificationState,
)
from app.models import Account, Transaction, TransactionStatus
from app.models.family_approval import FamilyApproval
from app.services import stoplist
from app.services.family_approval import matches_terms

CONTACT_LIMIT = 5
# Same 24 hours as switching off family protection or second confirmation.
CHANGE_GRACE = timedelta(hours=24)


class TrustedContactService:
    def __init__(self, session: AsyncSession, cfg: IntegrationSettings) -> None:
        self.session = session
        self.cfg = cfg

    async def invite(self, owner: uuid.UUID, body: InviteRequest) -> InvitationOut:
        # Serialize per account: cap and concurrent invitation creation are atomic on PostgreSQL.
        account = await self.session.scalar(
            select(Account).where(Account.id == owner).with_for_update(key_share=True)
        )
        if account is None:
            raise IntegrationError(404, "owner_not_found")
        if await settle_due(self.session, owner=owner):
            await self.session.commit()
        existing = list(
            (
                await self.session.scalars(
                    select(TrustedContact).where(
                        TrustedContact.owner_id == owner,
                        TrustedContact.state != ContactState.REVOKED,
                        TrustedContact.is_jury.is_(False),
                    )
                )
            ).all()
        )
        if len(existing) >= CONTACT_LIMIT:
            raise IntegrationError(409, "contact_limit_reached")
        token = secrets.token_urlsafe(32)
        contact = TrustedContact(
            id=uuid.uuid4(),
            owner_id=owner,
            language=body.language,
            invitation_hash=hashlib.sha256(token.encode()).hexdigest(),
            invitation_expires_at=utcnow() + timedelta(seconds=self.cfg.invitation_ttl_seconds),
            state=ContactState.PENDING,
            phone_hash=family.phone_hash(self.cfg, body.phone) if body.phone else None,
        )
        self.session.add(contact)
        record(self.session, owner, contact.id, contact.id, "CONTACT_PENDING_CONSENT")
        await self.session.commit()
        return InvitationOut(
            contact=ContactOut.model_validate(contact),
            invitation_token=token,
            expires_at=contact.invitation_expires_at,
        )

    async def preferences(
        self, owner: uuid.UUID, contact_id: uuid.UUID, body: ContactPreferences
    ) -> TrustedContact:
        row = await self.get_contact(contact_id)
        if row.owner_id != owner:
            raise IntegrationError(404, "contact_not_found")
        if row.state == ContactState.REVOKED:
            raise IntegrationError(409, "contact_revoked")
        changed = False
        if (row.alias, row.language) != (body.alias, body.language):
            row.alias = body.alias
            row.language = body.language
            record(self.session, owner, row.id, row.id, "CONTACT_PREFERENCES_UPDATED")
            changed = True
        if body.notifications_enabled and row.mute_at is not None:
            row.mute_at = None
            self._drop_unsent_notice(row)
            record(self.session, owner, row.id, row.id, "CONTACT_MUTE_CANCELLED")
            changed = True
        elif body.notifications_enabled != row.notifications_enabled:
            if body.notifications_enabled or not consented(row):
                row.notifications_enabled = body.notifications_enabled
                record(self.session, owner, row.id, row.id, "CONTACT_PREFERENCES_UPDATED")
            elif row.mute_at is None:
                # Silencing a guardian is what a scammer asks for first: it waits like removal.
                row.mute_at = utcnow() + CHANGE_GRACE
                row.change_notice = "queued"
                record(self.session, owner, row.id, row.id, "CONTACT_MUTE_SCHEDULED")
            changed = True
        if changed:
            await self.session.commit()
        return row

    async def keep(self, owner: uuid.UUID, contact_id: uuid.UUID) -> TrustedContact:
        """Cancel the owner's pending removal or silencing; the contact stays as it was."""
        row = await self.get_contact(contact_id)
        if row.owner_id != owner:
            raise IntegrationError(404, "contact_not_found")
        if row.state == ContactState.REVOKED:
            raise IntegrationError(409, "contact_revoked")
        if row.revoke_at is not None or row.mute_at is not None:
            row.revoke_at = row.mute_at = None
            self._drop_unsent_notice(row)
            record(self.session, owner, row.id, row.id, "CONTACT_CHANGE_CANCELLED")
            await self.session.commit()
        return row

    @staticmethod
    def _drop_unsent_notice(row: TrustedContact) -> None:
        if row.change_notice == "queued" and row.revoke_at is None and row.mute_at is None:
            row.change_notice = None

    async def contacts(self, owner: uuid.UUID) -> ContactsOut:
        if await settle_due(self.session, owner=owner):
            await self.session.commit()
        rows = list(
            (
                await self.session.scalars(
                    select(TrustedContact)
                    .where(
                        TrustedContact.owner_id == owner,
                        TrustedContact.is_jury.is_(False),
                    )
                    .order_by(TrustedContact.created_at)
                )
            ).all()
        )
        active = [r for r in rows if r.state != ContactState.REVOKED]
        state = (
            ContactState.VERIFIED
            if any(r.state == ContactState.VERIFIED for r in active)
            else ContactState.PENDING
            if active
            else ContactState.NOT_CONFIGURED
        )
        return ContactsOut(state=state, contacts=[ContactOut.model_validate(r) for r in rows])

    async def get_contact(self, contact_id: uuid.UUID) -> TrustedContact:
        row = await self.session.scalar(
            select(TrustedContact)
            .where(
                TrustedContact.id == contact_id,
            )
            .execution_options(populate_existing=True)
            .with_for_update()
        )
        if row is None:
            raise IntegrationError(404, "contact_not_found")
        if settle(self.session, row, utcnow()):
            await flush_revokes(self.session)
        return row

    async def bind(self, token: str, chat_id: int) -> TrustedContact:
        row = await self.session.scalar(
            select(TrustedContact)
            .where(
                TrustedContact.invitation_hash == hashlib.sha256(token.encode()).hexdigest(),
            )
            .with_for_update()
        )
        if (
            row is None
            or row.state != ContactState.PENDING
            or row.invitation_expires_at <= utcnow()
        ):
            raise IntegrationError(409, "invalid_expired_or_used_invitation")
        # Only a Telegram-authenticated private sender (or privileged fake simulator) reaches here.
        row.telegram_chat_id = str(chat_id)
        row.invitation_hash = None
        record(self.session, row.owner_id, row.id, row.id, "CONTACT_BOUND_AWAITING_CONSENT")
        await self.session.commit()
        return row

    async def consent(self, contact_id: uuid.UUID, chat_id: int) -> TrustedContact:
        row = await self.get_contact(contact_id)
        if row.telegram_chat_id != str(chat_id):
            raise IntegrationError(404, "contact_not_found")
        if row.state == ContactState.VERIFIED:
            return row
        if row.state != ContactState.PENDING or row.invitation_expires_at <= utcnow():
            raise IntegrationError(409, "contact_not_pending")
        if row.phone_hash and not row.phone_verified_at:
            raise IntegrationError(409, "phone_verification_required")
        if row.contact_consented_at:  # already waiting for the family's answer
            return row
        row.contact_consented_at = utcnow()
        approvers = [] if row.is_jury else await family.others(self.session, row)
        if approvers:
            # The client approved the first person in the app; later ones need a trusted person.
            row.invitation_expires_at = utcnow() + family.APPROVAL_TTL
            await family.notify(self.session, row, approvers, "approve_new")
            record(self.session, row.owner_id, row.id, row.id, "CONTACT_AWAITING_FAMILY")
        else:
            row.state = ContactState.VERIFIED
            record(self.session, row.owner_id, row.id, row.id, row.state)
        await self.session.commit()
        return row

    async def verify_phone(self, chat_id: int, phone: str) -> TrustedContact:
        """The number Telegram vouches for must be the one the client typed."""
        row = await self.session.scalar(
            select(TrustedContact)
            .where(
                TrustedContact.telegram_chat_id == str(chat_id),
                TrustedContact.state == ContactState.PENDING,
                TrustedContact.phone_hash.is_not(None),
                TrustedContact.phone_verified_at.is_(None),
                TrustedContact.invitation_expires_at > utcnow(),
            )
            .order_by(TrustedContact.created_at.desc())
            .with_for_update()
            .limit(1)
        )
        if row is None:
            raise IntegrationError(409, "contact_not_pending")
        if row.phone_hash != family.phone_hash(self.cfg, phone):
            record(self.session, row.owner_id, row.id, row.id, "CONTACT_PHONE_MISMATCH")
            await revoke_now(self.session, row)
            await self.session.commit()
            raise IntegrationError(409, "phone_mismatch")
        row.phone_verified_at = utcnow()
        record(self.session, row.owner_id, row.id, row.id, "CONTACT_PHONE_VERIFIED")
        await self.session.commit()
        return row

    async def decide_member(
        self, notice_id: uuid.UUID, chat_id: int, approve: bool
    ) -> TrustedContact:
        notice = await self.session.get(FamilyNotice, notice_id, with_for_update=True)
        if notice is None or notice.kind != "approve_new":
            raise IntegrationError(404, "notification_not_found")
        approver = await self.get_contact(notice.contact_id)
        subject = await self.get_contact(notice.subject_id)
        if (
            approver.state != ContactState.VERIFIED
            or approver.telegram_chat_id != str(chat_id)
            or approver.owner_id != subject.owner_id
        ):
            raise IntegrationError(403, "invalid_callback")
        if (
            subject.state != ContactState.PENDING
            or subject.contact_consented_at is None
            or subject.invitation_expires_at <= utcnow()
        ):
            raise IntegrationError(409, "contact_not_pending")
        if approve:
            subject.state = ContactState.VERIFIED
            record(self.session, subject.owner_id, subject.id, approver.id, "CONTACT_VERIFIED")
        else:
            record(self.session, subject.owner_id, subject.id, approver.id, "CONTACT_REFUSED")
            await revoke_now(self.session, subject)
        await self.session.commit()
        return subject

    async def revoke(
        self,
        contact_id: uuid.UUID,
        *,
        owner: uuid.UUID | None = None,
        chat_id: int | None = None,
    ) -> TrustedContact:
        row = await self.get_contact(contact_id)
        if not (
            (owner is not None and row.owner_id == owner)
            or (chat_id is not None and row.telegram_chat_id == str(chat_id))
        ):
            raise IntegrationError(404, "contact_not_found")
        if row.state == ContactState.REVOKED:
            await self.session.commit()  # a due removal may have just been applied
            return row
        if chat_id is None and consented(row):
            # The owner's request waits 24 hours; the contact is told at once and keeps
            # receiving alerts meanwhile. The contact can always leave immediately.
            if row.revoke_at is None:
                row.revoke_at = utcnow() + CHANGE_GRACE
                row.change_notice = "queued"
                record(self.session, row.owner_id, row.id, row.id, "CONTACT_REVOCATION_SCHEDULED")
                await family.notify(
                    self.session, row, await family.others(self.session, row), "removal"
                )
            await self.session.commit()
            return row
        await revoke_now(self.session, row)
        await self.session.commit()
        return row

    async def enqueue(
        self,
        owner: uuid.UUID,
        transaction_id: uuid.UUID,
        contact_id: uuid.UUID,
        *,
        correlation_id: uuid.UUID | None = None,
    ) -> ContactNotification:
        contact = await self.get_contact(contact_id)
        if contact.owner_id != owner:
            raise IntegrationError(404, "contact_not_found")
        tx = await self.session.get(Transaction, transaction_id)
        if tx is None or tx.sender_id != owner:
            raise IntegrationError(404, "transaction_not_found")
        prior = await self.session.scalar(
            select(ContactNotification).where(
                ContactNotification.contact_id == contact_id,
                ContactNotification.transaction_id == transaction_id,
            )
        )
        if prior is not None:
            return prior
        if contact.state != ContactState.VERIFIED or contact.contact_consented_at is None:
            raise IntegrationError(409, "contact_consent_required")
        if not contact.notifications_enabled:
            raise IntegrationError(409, "contact_notifications_disabled")
        if (
            tx.status != TransactionStatus.COOLING_OFF
            or tx.cooling_until is None
            or tx.cooling_until <= utcnow()
        ):
            raise IntegrationError(409, "active_cooling_required")
        row = ContactNotification(
            id=uuid.uuid4(),
            owner_id=owner,
            contact_id=contact_id,
            transaction_id=transaction_id,
            correlation_id=correlation_id or uuid.uuid4(),
            expires_at=tx.cooling_until,
            state=NotificationState.QUEUED,
        )
        self.session.add(row)
        record(self.session, owner, row.id, row.correlation_id, row.state)
        await self.session.commit()
        return row

    async def callback(
        self,
        notification_id: uuid.UUID,
        chat_id: int,
        message_id: str | None,
        action: str,
    ) -> ContactNotification:
        # SQLite's gate covers the whole database and must precede even the
        # first SELECT: an in-memory database may have a single connection.
        identity = notification_id
        if self.session.get_bind().dialect.name == "postgresql":
            tx_id = await self.session.scalar(
                select(ContactNotification.transaction_id).where(
                    ContactNotification.id == notification_id
                )
            )
            if tx_id is None:
                raise IntegrationError(404, "notification_not_found")
            identity = tx_id
        async with serialized_identity(self.session, identity):
            row = await self.session.get(ContactNotification, notification_id)
            if row is None:
                raise IntegrationError(404, "notification_not_found")
            return await self._apply_callback(row, chat_id, message_id, action)

    async def _apply_callback(
        self, row: ContactNotification, chat_id: int, message_id: str | None, action: str
    ) -> ContactNotification:
        # Delivery and revocation acquire contact before notification too.
        contact = await self.get_contact(row.contact_id)
        await self.session.refresh(row, with_for_update=True)
        if (
            contact.state != ContactState.VERIFIED
            or contact.telegram_chat_id != str(chat_id)
            or message_id is None
            or row.message_id != message_id
        ):
            raise IntegrationError(403, "invalid_callback")
        if row.expires_at <= utcnow():
            raise IntegrationError(409, "notification_expired")
        if action not in {"ack", "suspect", "approve"}:
            raise IntegrationError(422, "invalid_callback_action")
        if row.state not in {
            NotificationState.SENT,
            NotificationState.ACKNOWLEDGED,
            NotificationState.SUSPICION,
        }:
            raise IntegrationError(409, "notification_not_sent")
        if action == "approve":
            approval = await self.session.get(
                FamilyApproval, row.transaction_id, with_for_update=True
            )
            tx = await self.session.get(Transaction, row.transaction_id)
            now = utcnow()
            suspected = await self.session.scalar(
                select(ContactNotification.id)
                .where(
                    ContactNotification.transaction_id == row.transaction_id,
                    ContactNotification.state == NotificationState.SUSPICION,
                )
                .limit(1)
            )
            if (
                approval is None
                or suspected is not None
                or tx is None
                or not matches_terms(approval, tx)
                or tx.sender_id != row.owner_id
                or contact.owner_id != row.owner_id
                or not self.cfg.approval_chat_allowed(row.owner_id, chat_id)
                or approval.contact_id != contact.id
                or approval.expires_at <= now
                or not contact.contact_consented_at
                or not contact.notifications_enabled
                or tx.status != TransactionStatus.COOLING_OFF
                or row.state == NotificationState.SUSPICION
            ):
                raise IntegrationError(409, "approval_unavailable")
            if approval.approved_at is None:
                approval.approved_at = now
                record(
                    self.session,
                    row.owner_id,
                    row.id,
                    row.correlation_id,
                    "FAMILY_APPROVAL_RECORDED",
                )
                await self.session.commit()
            return row
        target = (
            NotificationState.SUSPICION if action == "suspect" else NotificationState.ACKNOWLEDGED
        )
        # A late acknowledgment never erases a suspicion; replay produces no audit duplicates.
        if row.state not in {target, NotificationState.SUSPICION}:
            if target == NotificationState.SUSPICION:
                status = await self.session.scalar(
                    select(Transaction.status).where(
                        Transaction.id == row.transaction_id, Transaction.sender_id == row.owner_id
                    )
                )
                if status != TransactionStatus.COOLING_OFF:
                    raise IntegrationError(409, "active_cooling_required")
            row.state = target
            record(self.session, row.owner_id, row.id, row.correlation_id, row.state)
            if target == NotificationState.SUSPICION:
                recipient = await self.session.scalar(
                    select(Transaction.recipient_id).where(Transaction.id == row.transaction_id)
                )
                if recipient is not None and recipient != row.owner_id:
                    await stoplist.feed(
                        self.session, recipient, "guardian_scam", f"client:{row.owner_id}"
                    )
            await self.session.commit()
        return row


def consented(row: TrustedContact) -> bool:
    return row.state == ContactState.VERIFIED and row.contact_consented_at is not None


def settle(session: AsyncSession, row: TrustedContact, now: datetime) -> bool:
    """Apply the owner's pending change once its time has come. The row must be locked."""
    if row.state == ContactState.REVOKED:
        return False
    if row.revoke_at is not None and row.revoke_at <= now:
        session.info.setdefault(PENDING_REVOKES, []).append(row)
        _clear_contact(session, row)
        return True
    if row.mute_at is not None and row.mute_at <= now:
        row.mute_at = None
        row.notifications_enabled = False
        record(session, row.owner_id, row.id, row.id, "CONTACT_NOTIFICATIONS_DISABLED")
        return True
    return False


async def settle_due(
    session: AsyncSession, *, owner: uuid.UUID | None = None, limit: int = 50
) -> int:
    """Apply due changes (the worker calls this every tick; lists call it for one owner)."""
    now = utcnow()
    query = (
        select(TrustedContact)
        .where(
            TrustedContact.state != ContactState.REVOKED,
            or_(TrustedContact.revoke_at <= now, TrustedContact.mute_at <= now),
        )
        .order_by(TrustedContact.created_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
    )
    if owner is not None:
        query = query.where(TrustedContact.owner_id == owner)
    rows = list((await session.scalars(query)).all())
    count = sum(settle(session, row, now) for row in rows)
    await flush_revokes(session)
    return count


PENDING_REVOKES = "pending_contact_revokes"


def _clear_contact(session: AsyncSession, row: TrustedContact) -> None:
    row.state = ContactState.REVOKED
    row.invitation_hash = None
    row.telegram_chat_id = None
    row.phone_hash = None
    row.alias = ""
    row.notifications_enabled = False
    row.revoke_at = row.mute_at = None
    if row.change_notice == "queued":
        row.change_notice = None
    record(session, row.owner_id, row.id, row.id, row.state)


async def flush_revokes(session: AsyncSession) -> None:
    """Withdraw queued alerts of contacts revoked by settle() in this session."""
    for row in session.info.pop(PENDING_REVOKES, []):
        await _withdraw_queued(session, row)


async def revoke_now(session: AsyncSession, row: TrustedContact) -> None:
    _clear_contact(session, row)
    await _withdraw_queued(session, row)


async def _withdraw_queued(session: AsyncSession, row: TrustedContact) -> None:
    queued = await session.scalars(
        select(ContactNotification)
        .where(
            ContactNotification.contact_id == row.id,
            ContactNotification.state == NotificationState.QUEUED,
        )
        .with_for_update()
    )
    for notification in queued:
        notification.state = NotificationState.REVOKED
        record(
            session, row.owner_id, notification.id, notification.correlation_id, notification.state
        )
