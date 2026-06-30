from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean, ForeignKey, JSON
from sqlalchemy.orm import relationship
from datetime import datetime
from app.core.database import Base

class PantryItem(Base):
    __tablename__ = "pantry_items"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True, nullable=False)
    category = Column(String, index=True, nullable=True) # perishables, staples, supplies, etc.
    estimated_consumption_cycle_days = Column(Integer, nullable=True) # how often it is needed
    last_purchased_at = Column(DateTime, nullable=True)
    next_replenishment_due = Column(DateTime, nullable=True)
    preferred_quantity = Column(Float, default=1.0)
    preferred_unit = Column(String, nullable=True)
    confidence_score = Column(Float, default=1.0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class PurchaseHistory(Base):
    __tablename__ = "purchase_history"
    
    id = Column(Integer, primary_key=True, index=True)
    item_name = Column(String, index=True, nullable=False)
    quantity = Column(Float, nullable=False)
    unit = Column(String, nullable=True)
    price = Column(Float, nullable=True)
    source = Column(String, default="receipt") # receipt, instamart_order
    purchased_at = Column(DateTime, default=datetime.utcnow)
    metadata_info = Column(JSON, nullable=True) # contains receipt OCR info, etc.

class ReplenishmentSchedule(Base):
    __tablename__ = "replenishment_schedules"
    
    id = Column(Integer, primary_key=True, index=True)
    pantry_item_id = Column(Integer, ForeignKey("pantry_items.id"), nullable=True)
    item_name = Column(String, nullable=False)
    frequency_days = Column(Integer, nullable=False)
    next_run_at = Column(DateTime, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    pantry_item = relationship("PantryItem")

class UserPreference(Base):
    __tablename__ = "user_preferences"
    
    id = Column(Integer, primary_key=True, index=True)
    key = Column(String, unique=True, index=True, nullable=False) # e.g. "dietary_goals", "never_order_items"
    value = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class FeedbackLog(Base):
    __tablename__ = "feedback_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    item_name = Column(String, nullable=False)
    feedback_type = Column(String, nullable=False) # e.g. "skipped_schedule", "rejected_substitution", "quantity_dissatisfaction"
    details = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
