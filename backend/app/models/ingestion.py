from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SensorUpload(Base):
    """Metadata and audit record for an uploaded CSV or JSON sensor dataset."""

    __tablename__ = "sensor_uploads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    uploaded_by: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filepath: Mapped[str] = mapped_column(String(500), nullable=False)
    file_format: Mapped[str] = mapped_column(String(16), nullable=False)  # csv, json
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    file_hash_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(40), default="imported", nullable=False, index=True
    )  # previewed, imported, imported_with_warnings, failed
    row_count_raw: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    row_count_valid: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    row_count_invalid: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    row_count_duplicates: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    missing_timestamps_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    detected_timestamp_column: Mapped[str | None] = mapped_column(String(120), nullable=True)
    detected_schema: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    validation_report: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    imported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    equipment: Mapped["Equipment"] = relationship("Equipment", back_populates="sensor_uploads")
    readings: Mapped[list["SensorReading"]] = relationship(
        "SensorReading", back_populates="upload", cascade="all, delete-orphan"
    )
    quality_reports: Mapped[list["QualityReport"]] = relationship(
        "QualityReport", back_populates="upload", cascade="all, delete-orphan"
    )


class SensorReading(Base):
    """
    Processed sensor reading records stored separately from raw uploaded files.
    Invalid and duplicate rows are preserved with explicit flags and validation_issue
    so no invalid data is ever silently discarded.
    """

    __tablename__ = "sensor_readings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    upload_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("sensor_uploads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    equipment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True
    )
    row_index: Mapped[int] = mapped_column(Integer, nullable=False)
    timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    raw_timestamp: Mapped[str | None] = mapped_column(String(120), nullable=True)
    sensor_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    sensor_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    unit: Mapped[str] = mapped_column(String(40), default="unknown", nullable=False)
    raw_value: Mapped[str | None] = mapped_column(String(120), nullable=True)
    numeric_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_valid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    is_duplicate: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    validation_issue: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    upload: Mapped["SensorUpload"] = relationship("SensorUpload", back_populates="readings")
