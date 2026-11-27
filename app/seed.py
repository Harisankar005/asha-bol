"""Synthetic Demo Data Seeder for ASHA Bol.

Inserts 7 realistic synthetic visit records across Hindi, Malayalam, Tamil, and English.
Includes 3 flagged danger cases and 2 due/overdue follow-ups.
All names and data are strictly fictional.
"""

import json
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any
from app.database import get_connection, save_visit_record

SYNTHETIC_VISITS: List[Dict[str, Any]] = [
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
        "next_visit_date": (datetime.now(timezone.utc) + timedelta(days=21)).strftime("%Y-%m-%d"),
        "raw_transcript": "Sunita, 7 months pregnant, BP 118 by 76, iron tablets given, next visit in three weeks",
        "language": "en-IN",
        "danger_flags": [],
        "danger_reasons": [],
        "consent_given": True,
        "confirmed": True,
        "created_at": (datetime.now(timezone.utc) - timedelta(days=10)).isoformat(),
    },
    # 2. Flagged Danger Case: Hypertensive Emergency / Pre-eclampsia (Hindi)
    {
        "beneficiary_name": "Radha Devi (Synthetic)",
        "beneficiary_type": "pregnant woman",
        "visit_type": "Antenatal Care (ANC)",
        "pregnancy_months": 8,
        "bp_systolic": 150,
        "bp_diastolic": 100,
        "hemoglobin": 10.2,
        "symptoms": ["Severe headache (sar mein dard)", "Blurred vision (dhundhla dikh raha hai)"],
        "actions_taken": ["Emergency referral to District Hospital initiated", "Accompanied by ASHA in ambulance"],
        "next_visit_date": (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%d"),
        "raw_transcript": "Radha ka BP 150 by 100 hai, sar mein dard aur dhundhla dikh raha hai",
        "language": "hi-IN",
        "danger_flags": [
            "Hypertensive Crisis / Pre-eclampsia Risk",
            "Convulsions, Fits, or Severe Headache with Blurred Vision"
        ],
        "danger_reasons": [
            "Blood pressure at or above threshold (140/90 mmHg). Significant risk of gestational hypertension, pre-eclampsia, or cardiovascular crisis. Immediate medical officer review required.",
            "Reported convulsions/fits or severe headache accompanied by visual disturbances. Imminent signs of eclampsia or cerebral involvement requiring immediate emergency referral."
        ],
        "consent_given": True,
        "confirmed": True,
        "created_at": (datetime.now(timezone.utc) - timedelta(days=2)).isoformat(),
    },
    # 3. Flagged Danger Case: Newborn High Fever (English) - DUE FOLLOW-UP TODAY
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
        "next_visit_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),  # DUE TODAY
        "raw_transcript": "Newborn child Baby of Meera has fever 102 degrees, breast feeding monitored, PHC referral given",
        "language": "en-IN",
        "danger_flags": [
            "High Fever / Suspected Infection or Sepsis"
        ],
        "danger_reasons": [
            "Reported high fever (≥100.4°F or severe febrile symptoms in newborn). Risk of neonatal sepsis requiring immediate clinical intervention."
        ],
        "consent_given": True,
        "confirmed": True,
        "created_at": (datetime.now(timezone.utc) - timedelta(days=3)).isoformat(),
    },
    # 4. Flagged Danger Case: Obstetric Bleeding (Malayalam) - OVERDUE FOLLOW-UP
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
        "next_visit_date": (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%d"),  # OVERDUE
        "raw_transcript": "Priya, 6 maasam garbham, rakthasravam undu, hospital referral advised",
        "language": "ml-IN",
        "danger_flags": [
            "Heavy Bleeding / Hemorrhage"
        ],
        "danger_reasons": [
            "Reported heavy vaginal bleeding or severe hemorrhage. Life-threatening obstetric emergency requiring immediate hospital transfer."
        ],
        "consent_given": True,
        "confirmed": True,
        "created_at": (datetime.now(timezone.utc) - timedelta(days=5)).isoformat(),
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
        "next_visit_date": (datetime.now(timezone.utc) + timedelta(days=30)).strftime("%Y-%m-%d"),
        "raw_transcript": "Child Kavitha, 3 months old, pentavalent vaccination given, paracetamol syrup provided",
        "language": "ta-IN",
        "danger_flags": [],
        "danger_reasons": [],
        "consent_given": True,
        "confirmed": True,
        "created_at": (datetime.now(timezone.utc) - timedelta(days=7)).isoformat(),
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
        "next_visit_date": (datetime.now(timezone.utc) + timedelta(days=14)).strftime("%Y-%m-%d"),
        "raw_transcript": "Anjali ka BP 120 by 80, 5 mahine garbhvati, calcium aur iron tablets di",
        "language": "hi-IN",
        "danger_flags": [],
        "danger_reasons": [],
        "consent_given": True,
        "confirmed": True,
        "created_at": (datetime.now(timezone.utc) - timedelta(days=4)).isoformat(),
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
        "next_visit_date": (datetime.now(timezone.utc) + timedelta(days=28)).strftime("%Y-%m-%d"),
        "raw_transcript": "Fatima PNC visit day 14, BP 116 by 74, baby feeding well, cord healed, next visit in one month",
        "language": "en-IN",
        "danger_flags": [],
        "danger_reasons": [],
        "consent_given": True,
        "confirmed": True,
        "created_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),
    }
]

def seed_database(force: bool = False) -> int:
    """Inserts synthetic demo records into the database.
    
    If force is False, only seeds when visits table is empty.
    Returns number of records seeded.
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM visits")
    count = cursor.fetchone()[0]
    conn.close()

    if count > 0 and not force:
        return 0

    seeded_count = 0
    for visit in SYNTHETIC_VISITS:
        try:
            save_visit_record(visit)
            seeded_count += 1
        except Exception as e:
            print(f"Error seeding record: {e}")

    return seeded_count

if __name__ == "__main__":
    count = seed_database(force=True)
    print(f"Successfully seeded {count} synthetic records into ASHA Bol database.")
