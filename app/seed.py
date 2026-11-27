"""Synthetic Demo Data Seeder for ASHA Bol.

Inserts 7 realistic synthetic visit records across Hindi, Malayalam, Tamil, and English.
Dates are calculated dynamically relative to today (at least one overdue, at least one due today).
All names and data are strictly fictional.
"""

from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from app.config import get_app_now
from app.database import init_db, get_connection, save_visit_record

def generate_synthetic_visits(reference_utc: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Generates 7 synthetic visits with dates relative to today in APP_TIMEZONE (default Asia/Kolkata)."""
    now = get_app_now(reference_utc)
    today_str = now.strftime("%Y-%m-%d")
    overdue_str = (now - timedelta(days=2)).strftime("%Y-%m-%d")
    tomorrow_str = (now + timedelta(days=1)).strftime("%Y-%m-%d")
    two_weeks_str = (now + timedelta(days=14)).strftime("%Y-%m-%d")
    three_weeks_str = (now + timedelta(days=21)).strftime("%Y-%m-%d")
    four_weeks_str = (now + timedelta(days=28)).strftime("%Y-%m-%d")
    month_str = (now + timedelta(days=30)).strftime("%Y-%m-%d")

    return [
        # 1. Normal ANC visit (English)
        {
            "beneficiary_name": "Sunita Verma (Synthetic)",
            "beneficiary_type": "pregnant woman",
            "visit_type": "Antenatal Care (ANC)",
            "pregnancy_months": 7,
            "bp_systolic": 118,
            "bp_diastolic": 76,
            "hemoglobin": 11.8,
            "symptoms": [],
            "actions_taken": ["Iron & Folic Acid (IFA) tablets distributed", "Nutritional counselling"],
            "next_visit_date": three_weeks_str,
            "raw_transcript": "Sunita, 7 months pregnant, BP 118 by 76, iron tablets given, next visit in three weeks",
            "language": "en-IN",
            "danger_flags": [],
            "danger_reasons": [],
            "consent_given": True,
            "confirmed": True,
            "created_at": (now - timedelta(days=10)).isoformat(),
        },
        # 2. Flagged Danger Case: High Blood Pressure (Hindi)
        {
            "beneficiary_name": "Radha Devi (Synthetic)",
            "beneficiary_type": "pregnant woman",
            "visit_type": "Antenatal Care (ANC)",
            "pregnancy_months": 8,
            "bp_systolic": 150,
            "bp_diastolic": 100,
            "hemoglobin": 10.2,
            "symptoms": ["Severe headache (sar mein dard)", "Blurred vision (dhundhla dikh raha hai)"],
            "actions_taken": ["Referred to Community Health Centre", "Accompanied by ASHA worker"],
            "next_visit_date": tomorrow_str,
            "raw_transcript": "Radha ka BP 150 by 100 hai, sar mein dard aur dhundhla dikh raha hai",
            "language": "hi-IN",
            "danger_flags": [
                "Blood Pressure At or Above 140/90 Threshold",
                "Convulsions, Fits, or Severe Headache with Blurred Vision"
            ],
            "danger_reasons": [
                "Blood pressure 150/100 mmHg is at or above illustrative threshold (140/90 mmHg). Prompt referral to ANM or Primary Health Centre (PHC) recommended.",
                "Reported severe headache accompanied by blurred vision. Prompt clinical referral to Medical Officer advised."
            ],
            "consent_given": True,
            "confirmed": True,
            "created_at": (now - timedelta(days=2)).isoformat(),
        },
        # 3. Flagged Danger Case: Newborn High Fever (English) - DUE TODAY
        {
            "beneficiary_name": "Baby of Meera (Synthetic)",
            "beneficiary_type": "newborn",
            "visit_type": "Home Based Newborn Care (HBNC)",
            "pregnancy_months": None,
            "bp_systolic": None,
            "bp_diastolic": None,
            "hemoglobin": None,
            "symptoms": ["High fever (102°F)", "Mild lethargy"],
            "actions_taken": ["Referred urgently to Primary Health Centre", "Paracetamol drop prescribed by MO"],
            "next_visit_date": today_str,  # DUE TODAY
            "raw_transcript": "Newborn child Baby of Meera has fever 102 degrees, breast feeding monitored, PHC referral given",
            "language": "en-IN",
            "danger_flags": [
                "High Fever / Acute Temperature Elevation"
            ],
            "danger_reasons": [
                "Observed high fever (102°F in newborn). Prompt clinical evaluation by Medical Officer recommended."
            ],
            "consent_given": True,
            "confirmed": True,
            "created_at": (now - timedelta(days=3)).isoformat(),
        },
        # 4. Flagged Danger Case: Obstetric Bleeding (Malayalam) - OVERDUE
        {
            "beneficiary_name": "Priya Nair (Synthetic)",
            "beneficiary_type": "pregnant woman",
            "visit_type": "Antenatal Care (ANC)",
            "pregnancy_months": 6,
            "bp_systolic": 115,
            "bp_diastolic": 75,
            "hemoglobin": 9.5,
            "symptoms": ["Heavy vaginal bleeding (rakthasravam)"],
            "actions_taken": ["Immediate ambulance transfer to Taluk Hospital", "Family counselled"],
            "next_visit_date": overdue_str,  # OVERDUE
            "raw_transcript": "Priya, 6 maasam garbham, rakthasravam undu, hospital referral advised",
            "language": "ml-IN",
            "danger_flags": [
                "Heavy Vaginal Bleeding Reported"
            ],
            "danger_reasons": [
                "Reported heavy vaginal bleeding. Prompt transfer to nearest equipped healthcare facility recommended."
            ],
            "consent_given": True,
            "confirmed": True,
            "created_at": (now - timedelta(days=5)).isoformat(),
        },
        # 5. Routine Child Immunization Visit (Tamil)
        {
            "beneficiary_name": "Kavitha Murugan (Synthetic)",
            "beneficiary_type": "child",
            "visit_type": "Child Immunization (Pentavalent-3)",
            "pregnancy_months": None,
            "bp_systolic": None,
            "bp_diastolic": None,
            "hemoglobin": 12.1,
            "symptoms": [],
            "actions_taken": ["Pentavalent 3 and Rota vaccines administered", "Paracetamol syrup given for post-vaccine fever"],
            "next_visit_date": month_str,
            "raw_transcript": "Child Kavitha, 3 months old, pentavalent vaccination given, paracetamol syrup provided",
            "language": "ta-IN",
            "danger_flags": [],
            "danger_reasons": [],
            "consent_given": True,
            "confirmed": True,
            "created_at": (now - timedelta(days=7)).isoformat(),
        },
        # 6. Routine ANC Visit (Hindi)
        {
            "beneficiary_name": "Anjali Sharma (Synthetic)",
            "beneficiary_type": "pregnant woman",
            "visit_type": "Antenatal Care (ANC)",
            "pregnancy_months": 5,
            "bp_systolic": 120,
            "bp_diastolic": 80,
            "hemoglobin": 11.2,
            "symptoms": [],
            "actions_taken": ["Calcium and IFA tablets provided", "Tetanus Toxoid injection given"],
            "next_visit_date": two_weeks_str,
            "raw_transcript": "Anjali ka BP 120 by 80, 5 mahine garbhvati, calcium aur iron tablets di",
            "language": "hi-IN",
            "danger_flags": [],
            "danger_reasons": [],
            "consent_given": True,
            "confirmed": True,
            "created_at": (now - timedelta(days=4)).isoformat(),
        },
        # 7. Postnatal Care Visit (English)
        {
            "beneficiary_name": "Fatima Bi (Synthetic)",
            "beneficiary_type": "pregnant woman",
            "visit_type": "Postnatal Care (PNC Day 14)",
            "pregnancy_months": None,
            "bp_systolic": 116,
            "bp_diastolic": 74,
            "hemoglobin": 11.0,
            "symptoms": [],
            "actions_taken": ["Cord care checked", "Exclusive breastfeeding supported", "Family planning counselling"],
            "next_visit_date": four_weeks_str,
            "raw_transcript": "Fatima PNC visit day 14, BP 116 by 74, baby feeding well, cord healed, next visit in one month",
            "language": "en-IN",
            "danger_flags": [],
            "danger_reasons": [],
            "consent_given": True,
            "confirmed": True,
            "created_at": (now - timedelta(days=1)).isoformat(),
        }
    ]

def seed_database(force: bool = False, only_if_demo_missing: bool = False, reference_utc: Optional[datetime] = None) -> int:
    """Inserts synthetic demo records into the database with relative dates.
    
    Ensures tables exist first (safe on fresh volume).
    - If only_if_demo_missing is True: checks whether any '(Synthetic)' record exists;
      if so, does nothing and returns 0 (idempotent button action).
    - Else if force is False: only seeds when visits table is completely empty (safe on restart).
    Returns number of records seeded.
    """
    init_db()
    conn = get_connection()
    cursor = conn.cursor()
    if only_if_demo_missing:
        cursor.execute("SELECT COUNT(*) FROM visits WHERE beneficiary_name LIKE '%(Synthetic)%'")
    else:
        cursor.execute("SELECT COUNT(*) FROM visits")
    count = cursor.fetchone()[0]
    conn.close()

    if count > 0 and (only_if_demo_missing or not force):
        return 0

    visits = generate_synthetic_visits(reference_utc=reference_utc)
    seeded_count = 0
    for visit in visits:
        try:
            save_visit_record(visit)
            seeded_count += 1
        except Exception as e:
            print(f"Error seeding record: {e}")

    return seeded_count

if __name__ == "__main__":
    count = seed_database(only_if_demo_missing=True)
    print(f"Successfully seeded {count} synthetic records into ASHA Bol database.")
