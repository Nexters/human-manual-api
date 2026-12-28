from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class UserRecord(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
    )
    primary_result_code: Mapped[str | None] = mapped_column(String(8), nullable=True)
    kakao_user_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    last_logged_in_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )


class AssessmentResultRecord(Base):
    __tablename__ = "assessment_results"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
    )
    result_code: Mapped[str] = mapped_column(String(8), unique=True, index=True)
    assessment_version: Mapped[str] = mapped_column(String(32))
    content_version: Mapped[str] = mapped_column(String(32))
    result_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql")
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    response_snapshot: Mapped[dict[str, Any] | None] = mapped_column(
        JSON(none_as_null=True).with_variant(JSONB(none_as_null=True), "postgresql"),
        nullable=True,
    )
    user_id: Mapped[int | None] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        index=True,
    )


class BackendUsageEventRecord(Base):
    __tablename__ = "backend_usage_events"
    __table_args__ = (
        Index("ix_backend_usage_events_name_occurred", "event_name", "occurred_at"),
        Index("ix_backend_usage_events_result_name", "result_code", "event_name"),
        Index("ix_backend_usage_events_related_name", "related_result_code", "event_name"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
    )
    event_name: Mapped[str] = mapped_column(String(32))
    result_code: Mapped[str] = mapped_column(String(8))
    related_result_code: Mapped[str | None] = mapped_column(String(8), nullable=True)
    compatibility_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    compatibility_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )


class RomanticRelationshipReportRecord(Base):
    __tablename__ = "romantic_relationship_reports"
    __table_args__ = (
        UniqueConstraint(
            "mine_result_code",
            "partner_result_code",
            "mine_gender",
            "partner_gender",
            # 같은 두 사람·같은 성별이라도 연인본과 친구본은 다른 글이다.
            "relationship_kind",
            # 고민을 적으면 글이 달라지므로, 고민이 다르면 다른 줄이어야 한다.
            "concern_digest",
            "prompt_version",
            "profile_version",
            "model",
            name="uq_romantic_report_generation_input",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    report_code: Mapped[str] = mapped_column(String(12), unique=True, index=True)
    mine_result_code: Mapped[str] = mapped_column(String(8), index=True)
    partner_result_code: Mapped[str] = mapped_column(String(8), index=True)
    mine_gender: Mapped[str] = mapped_column(String(20))
    partner_gender: Mapped[str] = mapped_column(String(20))
    # 관계 유형을 묻기 전에 만들어진 설명서는 모두 연인본이다.
    relationship_kind: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default="romantic"
    )
    # 고민 원문은 input_snapshot 에 두고, 키에는 길이가 고정된 지문만 쓴다.
    concern_digest: Mapped[str] = mapped_column(String(32), nullable=False, server_default="")
    prompt_version: Mapped[str] = mapped_column(String(32))
    profile_version: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(64))
    input_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql")
    )
    content: Mapped[str] = mapped_column(Text)
    provider_response_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class PaymentOrderRecord(Base):
    __tablename__ = "payment_orders"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
    )
    order_id: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
    )
    product_code: Mapped[str] = mapped_column(String(32))
    product_name: Mapped[str] = mapped_column(String(100))
    product_payload: Mapped[dict[str, Any]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql")
    )
    amount: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="KRW")
    status: Mapped[str] = mapped_column(String(16), index=True)
    kakaopay_tid: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)
    kakaopay_aid: Mapped[str | None] = mapped_column(String(20), nullable=True)
    payment_method_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    fulfillment_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # 설명서 생성을 시작한 시각. 생성이 끝나면 비운다. 끊긴 생성을 판별하는 데 쓴다.
    report_claimed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ReportShareRecord(Base):
    __tablename__ = "report_shares"

    order_id: Mapped[str] = mapped_column(
        ForeignKey("payment_orders.order_id", ondelete="CASCADE"), primary_key=True
    )
    token: Mapped[str] = mapped_column(String(43), unique=True)
    report_code: Mapped[str] = mapped_column(
        ForeignKey("romantic_relationship_reports.report_code", ondelete="CASCADE")
    )
    sections: Mapped[list[dict[str, Any]]] = mapped_column(JSON)


class PersonalReportRecord(Base):
    __tablename__ = "personal_reports"

    order_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("payment_orders.order_id", ondelete="CASCADE"), primary_key=True
    )
    nickname: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(64))
    prompt_version: Mapped[str] = mapped_column(String(64))
    profile_version: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class KakaoShareCredit(Base):
    __tablename__ = "kakao_share_credits"
    __table_args__ = (UniqueConstraint("result_code", "share_id"),)

    result_code: Mapped[str] = mapped_column(
        String(8),
        ForeignKey("assessment_results.result_code", ondelete="CASCADE"),
        primary_key=True,
    )
    room_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    share_id: Mapped[str] = mapped_column(String(36))
    event_digest: Mapped[str] = mapped_column(String(64), unique=True)
