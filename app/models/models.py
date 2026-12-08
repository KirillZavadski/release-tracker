from datetime import datetime, UTC
from typing import Optional, List
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import String, Text, ForeignKey, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.enums import Status_variable as statuses

db = SQLAlchemy()

from app.models.user import User

class Service(db.Model):
    __tablename__ = 'services'
    
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    repository_url: Mapped[Optional[str]] = mapped_column(String(200))

    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    
    releases: Mapped[List['Release']] = relationship(
                                                    'Release',
                                                    backref='service', 
                                                    cascade='all, delete-orphan',
                                                    lazy=True
                                                    )

    def to_dict(self) -> dict:
        return {
            'id': self.id,
            'name': self.name,
            'repository_url': self.repository_url
        }

class Release(db.Model):
    __tablename__ = 'releases'
    
    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[str] = mapped_column(String(50))
    changelog: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[statuses] = mapped_column(
        db.Enum(statuses),
        default=statuses.DRAFT,
        nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(default=datetime.now(UTC))
    deadline: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    
    service_id: Mapped[int] = mapped_column(ForeignKey('services.id', ondelete='CASCADE'))

    @property
    def is_deadline_reached(self) -> bool:
        if self.status != statuses.TESTING or self.deadline is None:
            return False
        now = datetime.now(UTC) if self.deadline.tzinfo else datetime.now()
        return now >= self.deadline

    def to_dict(self) -> dict:
        status_value = self.status.value if isinstance(self.status, statuses) else self.status
        return {
            'id': self.id,
            'version': self.version,
            'changelog': self.changelog,
            'status': self.status,
            'deadline': self.deadline.strftime('%d.%m.%Y %H:%M') if self.deadline else None,
            'deadline_iso': self.deadline.strftime('%Y-%m-%dT%H:%M') if self.deadline else None,
            'deadline_reached': self.is_deadline_reached,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'service_id': self.service_id,
        }
    

class CalendarEvent(db.Model):
    __tablename__ = "calendar_events"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    due_date = db.Column(db.Date, nullable=False, index=True)

    assignee_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    assignee = db.relationship("User", foreign_keys=[assignee_id], backref=db.backref("assigned_events", lazy="dynamic"))

    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_by = db.relationship("User", foreign_keys=[created_by_id])

    event_type = db.Column(db.String(32), nullable=False, default="custom", index=True)

    release_id = db.Column(db.Integer, db.ForeignKey("releases.id", ondelete="CASCADE"), nullable=True, index=True)
    release = db.relationship("Release", backref=db.backref("calendar_events", cascade="all, delete-orphan"))

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)