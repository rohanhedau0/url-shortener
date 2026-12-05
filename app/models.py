from datetime import datetime, timezone
from sqlalchemy import Column, BigInteger, String, DateTime, ForeignKey, Sequence, Index
from sqlalchemy.orm import relationship
from app.database import Base

# Start sequence at 100,000,000 so Base62 codes are at least 5 chars long
url_id_seq = Sequence("url_id_seq", start=100000000, increment=1)

class URL(Base):
    __tablename__ = "urls"

    id = Column(BigInteger, url_id_seq, primary_key=True, server_default=url_id_seq.next_value())
    short_code = Column(String(16), unique=True, index=True, nullable=True)
    original_url = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    expires_at = Column(DateTime(timezone=True), nullable=True)

    clicks = relationship("Click", back_populates="url", cascade="all, delete-orphan")


class Click(Base):
    __tablename__ = "clicks"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    url_id = Column(BigInteger, ForeignKey("urls.id", ondelete="CASCADE"), nullable=False)
    clicked_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    referrer = Column(String, nullable=True)
    device_type = Column(String(32), nullable=True)

    url = relationship("URL", back_populates="clicks")

    __table_args__ = (
        Index("ix_clicks_url_id_clicked_at", "url_id", "clicked_at"),
    )