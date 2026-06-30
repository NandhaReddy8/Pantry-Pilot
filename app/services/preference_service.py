import logging
from typing import Any, Optional
from sqlalchemy.orm import Session
from app.models.models import UserPreference

logger = logging.getLogger("pantry_pilot.preference_service")

class PreferenceService:
    def get_preference(self, db: Session, key: str) -> Optional[Any]:
        """
        Retrieves a user preference value by key.
        """
        try:
            pref = db.query(UserPreference).filter(UserPreference.key == key).first()
            if pref:
                return pref.value
            return None
        except Exception as e:
            logger.error(f"Error getting preference '{key}': {e}")
            return None

    def set_preference(self, db: Session, key: str, value: Any) -> Optional[UserPreference]:
        """
        Saves or updates a user preference value.
        """
        try:
            pref = db.query(UserPreference).filter(UserPreference.key == key).first()
            if pref:
                pref.value = value
            else:
                pref = UserPreference(key=key, value=value)
                db.add(pref)
            db.commit()
            return pref
        except Exception as e:
            logger.error(f"Error setting preference '{key}': {e}")
            db.rollback()
            return None

preference_service = PreferenceService()
