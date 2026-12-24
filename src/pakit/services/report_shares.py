import re
import secrets
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from pakit.core.models import PaymentOrderRecord as Order
from pakit.core.models import ReportShareRecord as Share
from pakit.core.models import RomanticRelationshipReportRecord as Report
from pakit.services.payment_service import ROMANTIC_REPORT_PRODUCT_CODE

Number = Annotated[int, Field(strict=True, ge=1, le=10)]


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    selected: list[Number] = Field(min_length=1, max_length=10)

    @model_validator(mode="after")
    def unique(self) -> Self:
        if len(set(self.selected)) != len(self.selected):
            raise ValueError("Duplicate section")
        return self


class ShareKey(BaseModel):
    token: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")


class Link(Selection, ShareKey):
    pass


class Section(BaseModel):
    number: Number
    title: str
    body: str


class Excerpt(BaseModel):
    sections: list[Section]


class Options(Excerpt):
    share: Link | None


class ShareConflict(Exception):
    pass


def split_sections(content: str) -> list[Section]:
    # Refuse partial or ambiguous boundaries rather than merging private sections.
    chunks = re.split(r"^##[ \t]+", content.replace("\r\n", "\n"), flags=re.M)[1:]
    if len(chunks) != 10:
        raise ShareConflict
    result = []
    for number, chunk in enumerate(chunks, 1):
        heading, _, body = chunk.partition("\n")
        match = re.fullmatch(rf"{number}\.[ \t]*(.+)", heading)
        if not match or not match[1].strip() or not body.strip():
            raise ShareConflict
        result.append(Section(number=number, title=match[1].strip(), body=body.strip()))
    return result


async def options(
    session: AsyncSession, order_id: str, user_id: int, selection: Selection | None = None
) -> Options | None:
    row = (
        await session.execute(
            select(Report.report_code, Report.content, Share)
            .select_from(Order)
            .join(Report, Report.report_code == Order.fulfillment_reference)
            .outerjoin(Share, Share.order_id == Order.order_id)
            .where(
                Order.order_id == order_id,
                Order.user_id == user_id,
                Order.status == "APPROVED",
                Order.product_code == ROMANTIC_REPORT_PRODUCT_CODE,
            )
        )
    ).one_or_none()
    if row is None:
        return None
    code, content, share = row
    sections = split_sections(content)
    if selection is not None:
        if share:
            raise ShareConflict
        share = Share(
            order_id=order_id,
            report_code=code,
            token=secrets.token_urlsafe(32),
            sections=[s.model_dump() for s in sections if s.number in selection.selected],
        )
        session.add(share)
        try:
            await session.flush()
        except IntegrityError as exc:
            await session.rollback()
            raise ShareConflict from exc
    link = (
        Link(token=share.token, selected=[s["number"] for s in share.sections]) if share else None
    )
    if selection is not None:
        await session.commit()
    return Options(sections=sections, share=link)


async def update_link(
    session: AsyncSession, order_id: str, user_id: int, link: Link
) -> Link | None:
    current = await options(session, order_id, user_id)
    if not current or not current.share or current.share.token != link.token:
        return None
    chosen = [s for s in current.sections if s.number in link.selected]
    # A delayed save must never overwrite a replacement link.
    saved = await session.scalar(
        update(Share)
        .where(Share.order_id == order_id, Share.token == link.token)
        .values(sections=[s.model_dump() for s in chosen])
        .returning(Share.order_id)
    )
    await session.commit()
    if saved is None:
        return None
    return Link(token=link.token, selected=[s.number for s in chosen])


async def read_shared(session: AsyncSession, token: str) -> Excerpt | None:
    data = await session.scalar(
        select(Share.sections)
        .join(Order, Order.order_id == Share.order_id)
        .where(
            Share.token == token,
            Order.status == "APPROVED",
            Order.product_code == ROMANTIC_REPORT_PRODUCT_CODE,
            Order.fulfillment_reference == Share.report_code,
        )
    )
    return Excerpt.model_validate({"sections": data}) if data else None


async def revoke(session: AsyncSession, order_id: str, user_id: int, token: str) -> None:
    await session.execute(
        delete(Share).where(
            Share.order_id == order_id,
            Share.token == token,
            Share.order_id.in_(select(Order.order_id).where(Order.user_id == user_id)),
        )
    )
    await session.commit()
