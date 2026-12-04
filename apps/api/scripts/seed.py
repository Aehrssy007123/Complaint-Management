"""Seed 25 realistic multilingual demo complaints (English/Hindi/Marathi/Hinglish)."""

from __future__ import annotations

import argparse
import io
import math
import struct
import uuid
import wave
from datetime import UTC, datetime, timedelta
from typing import Any

from app.adapters.storage import create_storage_adapter
from app.core.config import get_settings
from app.core.crypto import encrypt_audio_bytes
from app.db.session import get_session_factory
from app.models.audit_log import AuditLog
from app.models.complaint import Complaint
from app.models.enums import (
    ComplaintCategory,
    ComplaintPriority,
    ComplaintSentiment,
    ComplaintStatus,
    ProcessingState,
)
from app.models.status_history import StatusHistory
from app.repositories.user_repo import UserRepository
from app.services.analysis_service import compute_sla_due_at
from sqlalchemy import select

from scripts.seed_admin import seed_admin


def _synthesize_tone_wav(duration_seconds: float = 4.0, freq_hz: float = 320.0) -> bytes:
    """Create a valid mono 16kHz PCM WAV payload for waveform playback demos."""
    sample_rate = 16000
    n_samples = int(sample_rate * duration_seconds)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n_samples):
            envelope = 0.25 if (i // 4000) % 2 == 0 else 0.08
            val = int(32767 * envelope * math.sin(2.0 * math.pi * freq_hz * i / sample_rate))
            frames.extend(struct.pack("<h", val))
        wf.writeframes(bytes(frames))
    return buf.getvalue()


def _unit_vec(primary_idx: int, secondary_idx: int = 1, weight: float = 0.2) -> list[float]:
    vec = [0.0] * 384
    vec[primary_idx] = 1.0
    vec[secondary_idx] = weight
    norm = math.sqrt(sum(x * x for x in vec))
    return [round(x / norm, 6) for x in vec]


SEED_RECORDS: list[dict[str, Any]] = [
    {
        "filename": "seed-01-gbru-leak-mr.wav",
        "language": "Marathi",
        "customer_name": "रमेश जाधव",
        "customer_phone": "+919822104501",
        "transcript": (
            "माझ्या GBRU युनिटच्या इनलेट पाईपमधून कालपासून गॅस गळती होत आहे. कृपया "
            "तातडीने तंत्रज्ञ पाठवा."
        ),
        "transcript_en": (
            "Gas has been leaking from the inlet pipe of my GBRU unit since yesterday. "
            "Please send a technician urgently."
        ),
        "product": "GBRU",
        "category": ComplaintCategory.MANUFACTURING_ISSUE,
        "priority": ComplaintPriority.HIGH,
        "priority_reason": "Active gas leak presents an immediate safety hazard.",
        "sentiment": ComplaintSentiment.ANGRY,
        "confidence": 0.94,
        "status": ComplaintStatus.IN_PROGRESS,
        "hours_ago": 30,  # Overdue for 24h High SLA
        "summary": (
            "Customer reports an active gas leak from the GBRU inlet pipe since "
            "yesterday. Urgent technician visit requested."
        ),
        "suggested_reply": (
            "आम्ही तुमच्या तक्रारीची तात्काळ दखल घेतली आहे. आमचे तंत्रज्ञ आजच तपासणीसाठी "
            "येतील."
        ),
        "key_issues": ["Gas leak at inlet pipe", "Safety hazard"],
        "vec": _unit_vec(0, 1, 0.05),
    },
    {
        "filename": "seed-02-gbru-weld-hi.wav",
        "language": "Hindi",
        "customer_name": "सुरेश वर्मा",
        "customer_phone": "+919811223302",
        "transcript": (
            "मेरे GBRU बायोगैस प्लांट के जॉइंट वेल्ड से गैस लीक हो रही है और बदबू आ रही "
            "है।"
        ),
        "transcript_en": (
            "Gas is leaking from the joint weld of my GBRU biogas plant and there is a "
            "strong smell."
        ),
        "product": "GBRU",
        "category": ComplaintCategory.MANUFACTURING_ISSUE,
        "priority": ComplaintPriority.HIGH,
        "priority_reason": "Gas leak from biogas weld creates safety risk.",
        "sentiment": ComplaintSentiment.ANGRY,
        "confidence": 0.91,
        "status": ComplaintStatus.PENDING,
        "hours_ago": 8,
        "summary": (
            "Caller reports gas leaking from the joint weld of a GBRU biogas unit. "
            "Immediate inspection is needed."
        ),
        "suggested_reply": (
            "असुविधा के लिए खेद है। सुरक्षा प्राथमिकता के साथ हमारी टीम आपसे तुरंत संपर्क"
            " कर रही है।"
        ),
        "key_issues": ["Gas leak at joint weld", "Odor reported"],
        "vec": _unit_vec(0, 1, 0.12),  # Similar to seed-01
    },
    {
        "filename": "seed-03-nova-invoice-mr.wav",
        "language": "Marathi",
        "customer_name": "अनिता कुलकर्णी",
        "customer_phone": "+919850112203",
        "transcript": (
            "माझ्या NOVA मशीनच्या बिलावर GST नंबर चुकीचा आहे आणि तीन हजार रुपये जास्त "
            "लावले आहेत."
        ),
        "transcript_en": (
            "The GST number on my NOVA machine invoice is incorrect and three thousand "
            "rupees extra were billed."
        ),
        "product": "NOVA",
        "category": ComplaintCategory.INVOICE_ISSUE,
        "priority": ComplaintPriority.HIGH,
        "priority_reason": "Billing overcharge and incorrect GSTIN on tax invoice.",
        "sentiment": ComplaintSentiment.FRUSTRATED,
        "confidence": 0.89,
        "status": ComplaintStatus.PENDING,
        "hours_ago": 14,
        "summary": (
            "Dealer invoice for NOVA has an incorrect GSTIN and an overcharge of 3,000 "
            "INR. Customer requests revised billing."
        ),
        "suggested_reply": (
            "चुकीच्या बिलाबद्दल दिलगीर आहोत. आमची अकाउंट्स टीम सुधारित GST इनव्हॉइस लवकरच"
            " पाठवेल."
        ),
        "key_issues": ["Incorrect GSTIN", "Overcharge of 3,000 INR"],
        "vec": _unit_vec(2, 3, 0.1),
    },
    {
        "filename": "seed-04-iot-sensor-en.wav",
        "language": "English",
        "customer_name": "Vikram Desai",
        "customer_phone": "+919820445504",
        "transcript": (
            "My IoT Soil Moisture Sensor turns on fine, but the mobile app stays stuck at"
            " zero percent even after irrigation."
        ),
        "transcript_en": (
            "My IoT Soil Moisture Sensor turns on fine, but the mobile app stays stuck at"
            " zero percent even after irrigation."
        ),
        "product": "IoT Soil Moisture Sensor",
        "category": ComplaintCategory.PRODUCT_BUG,
        "priority": ComplaintPriority.MEDIUM,
        "priority_reason": (
            "Telemetry reading bug; manual soil checks remain a temporary workaround."
        ),
        "sentiment": ComplaintSentiment.FRUSTRATED,
        "confidence": 0.90,
        "status": ComplaintStatus.IN_PROGRESS,
        "hours_ago": 20,
        "summary": (
            "IoT Soil Moisture Sensor powers on normally but reports 0% moisture "
            "continuously in the mobile app."
        ),
        "suggested_reply": (
            "Thank you for reporting this. Our firmware team is reviewing your sensor "
            "telemetry and will push a calibration fix."
        ),
        "key_issues": ["App shows 0% moisture", "Telemetry calibration fault"],
        "vec": _unit_vec(4, 5, 0.1),
    },
    {
        "filename": "seed-05-solar-pump-delivery-hi.wav",
        "language": "Hindi",
        "customer_name": "महेश पटेल",
        "customer_phone": "+919826778805",
        "transcript": (
            "सोलर पंप कंट्रोलर ऑर्डर किए पंद्रह दिन हो गए हैं, अभी तक डिलीवरी नहीं मिली "
            "है।"
        ),
        "transcript_en": (
            "It has been fifteen days since I ordered the Solar Pump Controller and "
            "delivery still has not arrived."
        ),
        "product": "Solar Pump Controller",
        "category": ComplaintCategory.LATE_DELIVERY,
        "priority": ComplaintPriority.HIGH,
        "priority_reason": "Long 15-day shipment delay affecting farm irrigation.",
        "sentiment": ComplaintSentiment.ANGRY,
        "confidence": 0.87,
        "status": ComplaintStatus.PENDING,
        "hours_ago": 36,  # Overdue
        "summary": (
            "Customer has been waiting 15 days for Solar Pump Controller delivery. Urgent"
            " dispatch tracking requested."
        ),
        "suggested_reply": (
            "देरी के लिए क्षमा चाहते हैं। हम आपकी शिपमेंट की स्थिति जांचकर आज ही अपडेट "
            "साझा करेंगे।"
        ),
        "key_issues": ["15-day delivery delay", "Missing tracking update"],
        "vec": _unit_vec(6, 7, 0.1),
    },
    {
        "filename": "seed-06-chaff-assembly-mr.wav",
        "language": "Marathi",
        "customer_name": "संजय पवार",
        "customer_phone": "+919765441106",
        "transcript": (
            "कडबा कुट्टी मशीनचे स्टँड आणि मोटरचे बोल्ट जुळत नाहीत, आणि फिटिंगसाठी कोणीही "
            "तंत्रज्ञ आला नाही."
        ),
        "transcript_en": (
            "The chaff cutter stand and motor mounting bolts do not align, and no "
            "technician came for assembly."
        ),
        "product": "Electric Chaff Cutter",
        "category": ComplaintCategory.ASSEMBLING_ISSUE,
        "priority": ComplaintPriority.MEDIUM,
        "priority_reason": "Assembly alignment and technician scheduling issue.",
        "sentiment": ComplaintSentiment.FRUSTRATED,
        "confidence": 0.86,
        "status": ComplaintStatus.RESOLVED,
        "hours_ago": 50,
        "resolved_hours_after": 18,
        "summary": (
            "Electric Chaff Cutter motor plate does not align with stand holes and no "
            "assembly technician arrived."
        ),
        "suggested_reply": "अडचणीबद्दल दिलगीर आहोत. फिटिंगसाठी जवळचा तंत्रज्ञ तुमच्याशी संपर्क साधेल.",
        "key_issues": ["Stand bolt misalignment", "Technician no-show"],
        "vec": _unit_vec(8, 9, 0.1),
    },
    {
        "filename": "seed-07-iot-controller-hinglish.wav",
        "language": "Hinglish",
        "customer_name": "Arjun Mehta",
        "customer_phone": "+919898112207",
        "transcript": (
            "Mera IoT Smart Controller roz raat 2 baje app se disconnect ho jata hai aur "
            "motor schedule miss hota hai."
        ),
        "transcript_en": (
            "My IoT Smart Controller disconnects from the app every night at 2 AM and "
            "misses the motor schedule."
        ),
        "product": "IoT Smart Controller",
        "category": ComplaintCategory.PRODUCT_BUG,
        "priority": ComplaintPriority.MEDIUM,
        "priority_reason": (
            "Scheduled automation fails overnight; manual switching works as fallback."
        ),
        "sentiment": ComplaintSentiment.FRUSTRATED,
        "confidence": 0.85,
        "status": ComplaintStatus.PENDING,
        "hours_ago": 10,
        "summary": (
            "IoT Smart Controller disconnects nightly at 2 AM and skips automated pump "
            "schedules."
        ),
        "suggested_reply": (
            "Is dikkat ke liye khed hai. Humari IoT team aapke device logs check karke "
            "firmware update bhejegi."
        ),
        "key_issues": ["Nightly app disconnect", "Missed motor schedule"],
        "vec": _unit_vec(10, 11, 0.1),
    },
    {
        "filename": "seed-08-sprayer-crack-en.wav",
        "language": "English",
        "customer_name": "Kiran Rao",
        "customer_phone": "+919845009908",
        "transcript": (
            "We unboxed the Power Sprayer Unit today and the main tank seam is cracked "
            "straight out of the factory box."
        ),
        "transcript_en": (
            "We unboxed the Power Sprayer Unit today and the main tank seam is cracked "
            "straight out of the factory box."
        ),
        "product": "Power Sprayer Unit",
        "category": ComplaintCategory.MANUFACTURING_ISSUE,
        "priority": ComplaintPriority.HIGH,
        "priority_reason": "Chemical tank crack risks leakage during spraying.",
        "sentiment": ComplaintSentiment.FRUSTRATED,
        "confidence": 0.93,
        "status": ComplaintStatus.RESOLVED,
        "hours_ago": 40,
        "resolved_hours_after": 12,
        "summary": (
            "Power Sprayer Unit arrived out of the box with a cracked tank seam. "
            "Replacement unit requested."
        ),
        "suggested_reply": (
            "We apologize for the damaged tank. A replacement Power Sprayer Unit has been"
            " approved for immediate dispatch."
        ),
        "key_issues": ["Cracked tank seam out of box"],
        "vec": _unit_vec(12, 13, 0.1),
    },
    {
        "filename": "seed-09-unknown-low-conf-hi.wav",
        "language": "Hindi",
        "customer_name": "गोपाल सिंह",
        "customer_phone": "+919755332209",
        "transcript": "कल जो मशीन आई थी उसका छोटा वाला पुर्जा ठीक से फिट नहीं हो रहा है।",
        "transcript_en": (
            "The small part on the machine that arrived yesterday is not fitting "
            "properly."
        ),
        "product": "Unknown",
        "category": ComplaintCategory.ASSEMBLING_ISSUE,
        "priority": ComplaintPriority.LOW,
        "priority_reason": "Minor fitting clarification without safety or financial risk.",
        "sentiment": ComplaintSentiment.NEUTRAL,
        "confidence": 0.48,
        "status": ComplaintStatus.PENDING,
        "hours_ago": 5,
        "summary": (
            "Customer reports a small component on a newly delivered machine is not "
            "fitting properly."
        ),
        "suggested_reply": "कृपया मशीन का मॉडल नंबर साझा करें ताकि हम आपको सही असेंबली सहायता दे सकें।",
        "key_issues": ["Part fitting issue", "Product model unspecified"],
        "vec": _unit_vec(14, 15, 0.1),
    },
    {
        "filename": "seed-10-nova-delivery-en.wav",
        "language": "English",
        "customer_name": "Prakash Nair",
        "customer_phone": "+919847001110",
        "transcript": (
            "Our dealership ordered two NOVA units for a demo camp and the truck is "
            "delayed by four days."
        ),
        "transcript_en": (
            "Our dealership ordered two NOVA units for a demo camp and the truck is "
            "delayed by four days."
        ),
        "product": "NOVA",
        "category": ComplaintCategory.LATE_DELIVERY,
        "priority": ComplaintPriority.MEDIUM,
        "priority_reason": "4-day freight delay impacting dealer demonstration schedule.",
        "sentiment": ComplaintSentiment.FRUSTRATED,
        "confidence": 0.88,
        "status": ComplaintStatus.IN_PROGRESS,
        "hours_ago": 16,
        "summary": (
            "Dealer shipment of two NOVA units is delayed by four days ahead of a "
            "scheduled demonstration camp."
        ),
        "suggested_reply": (
            "We are coordinating with our logistics partner to expedite your NOVA "
            "shipment and share live ETA."
        ),
        "key_issues": ["4-day transport delay"],
        "vec": _unit_vec(16, 17, 0.1),
    },
    {
        "filename": "seed-11-solar-pump-refund-hi.wav",
        "language": "Hindi",
        "customer_name": "राजीव तिवारी",
        "customer_phone": "+919935112211",
        "transcript": (
            "कैंसिल किए गए सोलर पंप कंट्रोलर का रिफंड दो हफ्ते बाद भी बैंक खाते में नहीं "
            "आया है।"
        ),
        "transcript_en": (
            "The refund for my cancelled Solar Pump Controller has not reached my bank "
            "account even after two weeks."
        ),
        "product": "Solar Pump Controller",
        "category": ComplaintCategory.INVOICE_ISSUE,
        "priority": ComplaintPriority.HIGH,
        "priority_reason": "Unresolved payment refund after two weeks.",
        "sentiment": ComplaintSentiment.ANGRY,
        "confidence": 0.92,
        "status": ComplaintStatus.PENDING,
        "hours_ago": 28,  # Overdue
        "summary": (
            "Customer has not received a refund for a cancelled Solar Pump Controller "
            "order after two weeks."
        ),
        "suggested_reply": (
            "रिफंड में हुई देरी के लिए हमें खेद है। हमारी फाइनेंस टीम आज ही आपका UTR "
            "विवरण साझा करेगी।"
        ),
        "key_issues": ["Pending refund for 14 days"],
        "vec": _unit_vec(18, 19, 0.1),
    },
    {
        "filename": "seed-12-gbru-assembly-mr.wav",
        "language": "Marathi",
        "customer_name": "विलास शिंदे",
        "customer_phone": "+919823556612",
        "transcript": (
            "GBRU युनिट बसवताना इनलेट व्हॉल्व्हचे नट-बोल्ट पॅकेटमध्ये कमी आहेत आणि "
            "मॅन्युअल मराठीत नाही."
        ),
        "transcript_en": (
            "While installing the GBRU unit, inlet valve nuts and bolts are missing from "
            "the kit and the manual is not in Marathi."
        ),
        "product": "GBRU",
        "category": ComplaintCategory.ASSEMBLING_ISSUE,
        "priority": ComplaintPriority.MEDIUM,
        "priority_reason": "Missing installation hardware and regional manual.",
        "sentiment": ComplaintSentiment.NEUTRAL,
        "confidence": 0.84,
        "status": ComplaintStatus.RESOLVED,
        "hours_ago": 70,
        "resolved_hours_after": 22,
        "summary": (
            "GBRU installation kit is missing inlet valve fasteners and lacks a Marathi "
            "setup manual."
        ),
        "suggested_reply": "आम्ही आजच सुटे नट-बोल्ट आणि मराठी इन्स्टॉलेशन गाईड पाठवत आहोत.",
        "key_issues": ["Missing fasteners", "No Marathi manual"],
        "vec": _unit_vec(20, 21, 0.1),
    },
    {
        "filename": "seed-13-iot-controller-shock-en.wav",
        "language": "English",
        "customer_name": "Deepak Kulkarni",
        "customer_phone": "+919822998813",
        "transcript": (
            "The IoT Smart Controller casing gave a mild electric shock and sparked near "
            "the relay terminal."
        ),
        "transcript_en": (
            "The IoT Smart Controller casing gave a mild electric shock and sparked near "
            "the relay terminal."
        ),
        "product": "IoT Smart Controller",
        "category": ComplaintCategory.MANUFACTURING_ISSUE,
        "priority": ComplaintPriority.HIGH,
        "priority_reason": "Electric shock and sparking pose severe safety risk.",
        "sentiment": ComplaintSentiment.ANGRY,
        "confidence": 0.96,
        "status": ComplaintStatus.IN_PROGRESS,
        "hours_ago": 6,
        "summary": (
            "Caller reports sparking and mild electric shock from the IoT Smart "
            "Controller enclosure. Immediate isolation advised."
        ),
        "suggested_reply": (
            "Please switch off the main power immediately. A senior safety technician is "
            "being dispatched to replace the unit."
        ),
        "key_issues": ["Electric shock hazard", "Sparking relay terminal"],
        "vec": _unit_vec(22, 23, 0.1),
    },
    {
        "filename": "seed-14-chaff-delivery-hi.wav",
        "language": "Hindi",
        "customer_name": "बलवीर सिंह",
        "customer_phone": "+919414001114",
        "transcript": (
            "हमने जो कडबा कुट्टी मशीन बुक की थी वह चार दिन बाद आज गोदाम से निकली भी नहीं "
            "है।"
        ),
        "transcript_en": (
            "The chaff cutter machine we booked four days ago has still not been "
            "dispatched from the warehouse."
        ),
        "product": "Electric Chaff Cutter",
        "category": ComplaintCategory.LATE_DELIVERY,
        "priority": ComplaintPriority.MEDIUM,
        "priority_reason": "Dispatch delay of 4 days without immediate urgency.",
        "sentiment": ComplaintSentiment.FRUSTRATED,
        "confidence": 0.83,
        "status": ComplaintStatus.RESOLVED,
        "hours_ago": 96,
        "resolved_hours_after": 40,
        "summary": (
            "Electric Chaff Cutter order has remained un-dispatched for four days after "
            "booking."
        ),
        "suggested_reply": "हमने आपका डिस्पैच प्राथमिकता पर डाल दिया है और शाम तक ट्रैकिंग नंबर भेजेंगे।",
        "key_issues": ["Warehouse dispatch delay"],
        "vec": _unit_vec(24, 25, 0.1),
    },
    {
        "filename": "seed-15-sprayer-nozzle-en.wav",
        "language": "English",
        "customer_name": "Meera Joshi",
        "customer_phone": "+919820771115",
        "transcript": (
            "Could you clarify which brass nozzle size fits the Power Sprayer Unit for "
            "cotton crop spraying?"
        ),
        "transcript_en": (
            "Could you clarify which brass nozzle size fits the Power Sprayer Unit for "
            "cotton crop spraying?"
        ),
        "product": "Power Sprayer Unit",
        "category": ComplaintCategory.ASSEMBLING_ISSUE,
        "priority": ComplaintPriority.LOW,
        "priority_reason": "Minor accessory fitting query with no operational outage.",
        "sentiment": ComplaintSentiment.SATISFIED,
        "confidence": 0.79,
        "status": ComplaintStatus.RESOLVED,
        "hours_ago": 60,
        "resolved_hours_after": 6,
        "summary": (
            "Customer asks for compatible brass nozzle sizing on the Power Sprayer Unit "
            "for cotton spraying."
        ),
        "suggested_reply": (
            "The 1.5 mm dual-cone brass nozzle fits the Power Sprayer Unit cleanly for "
            "cotton spraying."
        ),
        "key_issues": ["Nozzle compatibility query"],
        "vec": _unit_vec(26, 27, 0.1),
    },
    {
        "filename": "seed-16-nova-bug-hinglish.wav",
        "language": "Hinglish",
        "customer_name": "Rohit Sharma",
        "customer_phone": "+919810334416",
        "transcript": (
            "NOVA machine ka digital display error code E04 dikha raha hai jabki motor "
            "physically bilkul theek hai."
        ),
        "transcript_en": (
            "The NOVA machine digital display shows error code E04 even though the motor "
            "is physically fine."
        ),
        "product": "NOVA",
        "category": ComplaintCategory.PRODUCT_BUG,
        "priority": ComplaintPriority.MEDIUM,
        "priority_reason": "Firmware display error code; unit operates in manual mode.",
        "sentiment": ComplaintSentiment.FRUSTRATED,
        "confidence": 0.87,
        "status": ComplaintStatus.PENDING,
        "hours_ago": 18,
        "summary": (
            "NOVA display shows firmware error E04 while physical motor hardware appears "
            "intact."
        ),
        "suggested_reply": (
            "E04 error code solve karne ke liye humara service engineer aapko reset steps"
            " aur patch bhejega."
        ),
        "key_issues": ["Digital display error E04"],
        "vec": _unit_vec(28, 29, 0.1),
    },
    {
        "filename": "seed-17-gbru-invoice-mr.wav",
        "language": "Marathi",
        "customer_name": "नितीन बोरसे",
        "customer_phone": "+919822449917",
        "transcript": "GBRU सबसिडीसाठी पक्के बिल अजून मिळाले नाही, कृपया पीडीएफ पाठवा.",
        "transcript_en": (
            "I have not received the final tax invoice needed for the GBRU subsidy yet; "
            "please send the PDF."
        ),
        "product": "GBRU",
        "category": ComplaintCategory.INVOICE_ISSUE,
        "priority": ComplaintPriority.LOW,
        "priority_reason": "Routine copy of tax invoice requested for subsidy paperwork.",
        "sentiment": ComplaintSentiment.NEUTRAL,
        "confidence": 0.88,
        "status": ComplaintStatus.RESOLVED,
        "hours_ago": 48,
        "resolved_hours_after": 10,
        "summary": "Customer requests the final tax invoice PDF for GBRU subsidy submission.",
        "suggested_reply": "तुमचा GBRU कर-पावती इनव्हॉइस PDF आजच नोंदणीकृत क्रमांकावर पाठवला जाईल.",
        "key_issues": ["Missing subsidy tax invoice PDF"],
        "vec": _unit_vec(30, 31, 0.1),
    },
    {
        "filename": "seed-18-moisture-battery-en.wav",
        "language": "English",
        "customer_name": "Sandeep Reddy",
        "customer_phone": "+919849223318",
        "transcript": (
            "The IoT Soil Moisture Sensor battery casing is warped and water entered the "
            "circuit board during light rain."
        ),
        "transcript_en": (
            "The IoT Soil Moisture Sensor battery casing is warped and water entered the "
            "circuit board during light rain."
        ),
        "product": "IoT Soil Moisture Sensor",
        "category": ComplaintCategory.MANUFACTURING_ISSUE,
        "priority": ComplaintPriority.HIGH,
        "priority_reason": "Ingress seal manufacturing defect ruined sensor electronics.",
        "sentiment": ComplaintSentiment.ANGRY,
        "confidence": 0.91,
        "status": ComplaintStatus.PENDING,
        "hours_ago": 12,
        "summary": (
            "Warped battery casing on the IoT Soil Moisture Sensor allowed rain ingress "
            "and damaged the circuit board."
        ),
        "suggested_reply": (
            "We apologize for the seal failure and will replace your IoT Soil Moisture "
            "Sensor under warranty."
        ),
        "key_issues": ["Warped battery casing", "Water ingress damage"],
        "vec": _unit_vec(32, 33, 0.1),
    },
    {
        "filename": "seed-19-solar-pump-bug-hi.wav",
        "language": "Hindi",
        "customer_name": "अमित यादव",
        "customer_phone": "+919415889919",
        "transcript": (
            "सोलर पंप कंट्रोलर दोपहर में बारह बजे बिना कारण ओवर-वोल्टेज अलर्ट देकर "
            "रीस्टार्ट हो जाता है।"
        ),
        "transcript_en": (
            "The Solar Pump Controller throws a false over-voltage alert at noon and "
            "restarts without reason."
        ),
        "product": "Solar Pump Controller",
        "category": ComplaintCategory.PRODUCT_BUG,
        "priority": ComplaintPriority.MEDIUM,
        "priority_reason": "Control logic threshold bug interrupting midday pumping.",
        "sentiment": ComplaintSentiment.FRUSTRATED,
        "confidence": 0.85,
        "status": ComplaintStatus.IN_PROGRESS,
        "hours_ago": 22,
        "summary": (
            "Solar Pump Controller triggers false over-voltage alerts around noon and "
            "reboots repeatedly."
        ),
        "suggested_reply": (
            "हमारी इंजीनियरिंग टीम आपके कंट्रोलर का वोल्टेज थ्रेशोल्ड लॉग जांचकर अपडेट "
            "देगी।"
        ),
        "key_issues": ["False over-voltage alert", "Unexpected controller reboot"],
        "vec": _unit_vec(34, 35, 0.1),
    },
    {
        "filename": "seed-20-chaff-blade-mr.wav",
        "language": "Marathi",
        "customer_name": "गणेश मोरे",
        "customer_phone": "+919823110020",
        "transcript": "नवीन कडबा कुट्टी मशीनच्या मुख्य ब्लेडला बॉक्समधून काढताच तडा गेलेला दिसला.",
        "transcript_en": (
            "The main blade on the new Electric Chaff Cutter had a visible crack right "
            "out of the shipping box."
        ),
        "product": "Electric Chaff Cutter",
        "category": ComplaintCategory.MANUFACTURING_ISSUE,
        "priority": ComplaintPriority.HIGH,
        "priority_reason": "Cracked cutting blade poses severe mechanical safety risk.",
        "sentiment": ComplaintSentiment.ANGRY,
        "confidence": 0.93,
        "status": ComplaintStatus.RESOLVED,
        "hours_ago": 35,
        "resolved_hours_after": 14,
        "summary": (
            "Electric Chaff Cutter arrived with a cracked main blade out of the box, "
            "creating an unsafe operating condition."
        ),
        "suggested_reply": "कृपया क्रॅक ब्लेड वापरू नका; आम्ही आजच नवीन ब्लेड सेट पाठवत आहोत.",
        "key_issues": ["Cracked main blade", "Safety risk"],
        "vec": _unit_vec(36, 37, 0.1),
    },
    {
        "filename": "seed-21-sprayer-delivery-en.wav",
        "language": "English",
        "customer_name": "Harish Menon",
        "customer_phone": "+919895443321",
        "transcript": (
            "Three Power Sprayer Units were promised for Monday delivery to our "
            "cooperative store, still waiting on Thursday."
        ),
        "transcript_en": (
            "Three Power Sprayer Units were promised for Monday delivery to our "
            "cooperative store, still waiting on Thursday."
        ),
        "product": "Power Sprayer Unit",
        "category": ComplaintCategory.LATE_DELIVERY,
        "priority": ComplaintPriority.MEDIUM,
        "priority_reason": "3-day delivery slip for dealer cooperative order.",
        "sentiment": ComplaintSentiment.FRUSTRATED,
        "confidence": 0.86,
        "status": ComplaintStatus.PENDING,
        "hours_ago": 15,
        "summary": (
            "Cooperative store shipment of three Power Sprayer Units is three days "
            "overdue from Monday ETA."
        ),
        "suggested_reply": (
            "We are following up with the regional courier hub and will share confirmed "
            "delivery time today."
        ),
        "key_issues": ["3-day delivery delay"],
        "vec": _unit_vec(38, 39, 0.1),
    },
    {
        "filename": "seed-22-nova-assembly-hi.wav",
        "language": "Hindi",
        "customer_name": "दिनेश कुशवाहा",
        "customer_phone": "+919827665522",
        "transcript": (
            "NOVA सिस्टम की वायरिंग हार्नेस और ब्रैकेट की असेंबली में दिक्कत आ रही है, "
            "इंस्टॉलेशन वीडियो भेजें।"
        ),
        "transcript_en": (
            "We are having trouble assembling the NOVA system wiring harness and bracket;"
            " please send an installation video."
        ),
        "product": "NOVA",
        "category": ComplaintCategory.ASSEMBLING_ISSUE,
        "priority": ComplaintPriority.LOW,
        "priority_reason": "Installation guidance request without hardware failure.",
        "sentiment": ComplaintSentiment.NEUTRAL,
        "confidence": 0.82,
        "status": ComplaintStatus.RESOLVED,
        "hours_ago": 55,
        "resolved_hours_after": 5,
        "summary": (
            "Customer requests an installation video to help assemble the NOVA wiring "
            "harness and mounting bracket."
        ),
        "suggested_reply": (
            "हम आपको NOVA असेंबली वीडियो और हिंदी निर्देश अभी व्हाट्सएप/पोर्टल पर भेज रहे"
            " हैं।"
        ),
        "key_issues": ["Wiring harness assembly help needed"],
        "vec": _unit_vec(40, 41, 0.1),
    },
    {
        "filename": "seed-23-iot-invoice-en.wav",
        "language": "English",
        "customer_name": "Neha Kulkarni",
        "customer_phone": "+919820119923",
        "transcript": (
            "We were billed twice on our dealer account for the same IoT Smart Controller"
            " batch."
        ),
        "transcript_en": (
            "We were billed twice on our dealer account for the same IoT Smart Controller"
            " batch."
        ),
        "product": "IoT Smart Controller",
        "category": ComplaintCategory.INVOICE_ISSUE,
        "priority": ComplaintPriority.HIGH,
        "priority_reason": "Duplicate billing on dealer account requires urgent credit note.",
        "sentiment": ComplaintSentiment.ANGRY,
        "confidence": 0.95,
        "status": ComplaintStatus.IN_PROGRESS,
        "hours_ago": 11,
        "summary": (
            "Dealer reports duplicate billing for an IoT Smart Controller batch and "
            "requests a credit note."
        ),
        "suggested_reply": (
            "We have flagged the duplicate invoice and our billing desk is issuing a "
            "credit note immediately."
        ),
        "key_issues": ["Duplicate dealer billing"],
        "vec": _unit_vec(42, 43, 0.1),
    },
    {
        "filename": "seed-24-moisture-delivery-mr.wav",
        "language": "Marathi",
        "customer_name": "सुनील काळे",
        "customer_phone": "+919860554424",
        "transcript": (
            "मॉइश्चर सेन्सर आठ दिवसांपासून ट्रान्झिटमध्ये अडकलेला आहे, डिलिव्हरी कधी "
            "होईल?"
        ),
        "transcript_en": (
            "The moisture sensor has been stuck in transit for eight days; when will it "
            "be delivered?"
        ),
        "product": "IoT Soil Moisture Sensor",
        "category": ComplaintCategory.LATE_DELIVERY,
        "priority": ComplaintPriority.MEDIUM,
        "priority_reason": "8-day courier transit stall without urgent safety risk.",
        "sentiment": ComplaintSentiment.FRUSTRATED,
        "confidence": 0.84,
        "status": ComplaintStatus.PENDING,
        "hours_ago": 80,  # Overdue for 72h Medium SLA
        "summary": "IoT Soil Moisture Sensor parcel has remained stuck in transit for eight days.",
        "suggested_reply": (
            "कुरिअर ट्रान्झिट अडकल्याबद्दल दिलगीर आहोत; आम्ही आजच नवीन डिलिव्हरी तारीख "
            "कळवतो."
        ),
        "key_issues": ["8-day transit delay"],
        "vec": _unit_vec(44, 45, 0.1),
    },
    {
        "filename": "seed-25-solar-assembly-en.wav",
        "language": "English",
        "customer_name": "Rakesh Nair",
        "customer_phone": "+919847990025",
        "transcript": (
            "The Solar Pump Controller pole clamp is intact, but the mounting bracket kit"
            " only came with two bolts instead of four."
        ),
        "transcript_en": (
            "The Solar Pump Controller pole clamp is intact, but the mounting bracket kit"
            " only came with two bolts instead of four."
        ),
        "product": "Solar Pump Controller",
        "category": ComplaintCategory.ASSEMBLING_ISSUE,
        "priority": ComplaintPriority.LOW,
        "priority_reason": "Missing two standard mounting bolts; hardware store workaround exists.",
        "sentiment": ComplaintSentiment.NEUTRAL,
        "confidence": 0.87,
        "status": ComplaintStatus.PENDING,
        "hours_ago": 9,
        "admin_corrected": True,
        "summary": (
            "Solar Pump Controller mounting kit included only two of four required "
            "bracket bolts."
        ),
        "suggested_reply": (
            "We are dispatching the remaining mounting bolts today and regret the packing"
            " oversight."
        ),
        "key_issues": ["Two missing mounting bolts"],
        "vec": _unit_vec(46, 47, 0.1),
    },
]


def seed_complaints(*, reset: bool = False) -> tuple[int, int]:
    """Insert up to 25 realistic multilingual demo complaints; returns (created, skipped)."""
    seed_admin()
    settings = get_settings()
    storage = create_storage_adapter(settings)
    session_factory = get_session_factory()

    created = 0
    skipped = 0
    now = datetime.now(UTC)

    with session_factory() as db:
        admin_user = UserRepository(db).get_by_email(settings.ADMIN_SEED_EMAIL)
        existing_by_name = {
            c.original_filename: c
            for c in db.scalars(
                select(Complaint).where(Complaint.original_filename.like("seed-%"))
            ).all()
        }

        if reset and existing_by_name:
            for obj in existing_by_name.values():
                storage.delete(obj.audio_path)
                db.delete(obj)
            db.commit()
            existing_by_name.clear()

        for idx, entry in enumerate(SEED_RECORDS, start=1):
            fname = str(entry["filename"])
            if fname in existing_by_name:
                skipped += 1
                continue

            cid = uuid.uuid4()
            wav_bytes = _synthesize_tone_wav(duration_seconds=3.5, freq_hz=260.0 + idx * 12.0)
            encrypted_audio = encrypt_audio_bytes(wav_bytes, settings.AUDIO_ENCRYPTION_KEY)
            audio_key = storage.save(f"complaints/{cid}.enc", encrypted_audio)

            created_at = now - timedelta(hours=int(entry["hours_ago"]))
            status_val: ComplaintStatus = entry["status"]
            resolved_at = (
                created_at + timedelta(hours=int(entry.get("resolved_hours_after", 12)))
                if status_val == ComplaintStatus.RESOLVED
                else None
            )
            priority_val: ComplaintPriority = entry["priority"]
            sla_due_at = compute_sla_due_at(
                priority=priority_val,
                settings=settings,
                reference_time=created_at,
            )

            admin_corrected = bool(entry.get("admin_corrected", False))
            ai_original = {
                "product": entry["product"],
                "category": (
                    "Manufacturing Issue" if admin_corrected else entry["category"].value
                ),
                "summary": entry["summary"],
                "priority": priority_val.value,
                "priority_reason": entry["priority_reason"],
                "sentiment": entry["sentiment"].value,
                "confidence": entry["confidence"],
                "suggested_reply": entry["suggested_reply"],
                "key_issues": entry["key_issues"],
                "needs_review": entry["confidence"] < settings.CONFIDENCE_THRESHOLD
                or entry["product"] == "Unknown",
            }

            complaint = Complaint(
                id=cid,
                audio_path=audio_key,
                original_filename=fname,
                mime_type="audio/wav",
                transcript=entry["transcript"],
                transcript_en=entry["transcript_en"],
                transcript_segments=[
                    {"start": 0.0, "end": 1.8, "text": entry["transcript"][:60]},
                    {
                        "start": 1.8,
                        "end": 3.5,
                        "text": entry["transcript"][60:] or entry["transcript"],
                    },
                ],
                language=entry["language"],
                customer_name=entry["customer_name"],
                customer_phone=entry["customer_phone"],
                product=entry["product"],
                category=entry["category"],
                summary=entry["summary"],
                priority=priority_val,
                priority_reason=entry["priority_reason"],
                sentiment=entry["sentiment"],
                confidence=float(entry["confidence"]),
                needs_review=(
                    float(entry["confidence"]) < settings.CONFIDENCE_THRESHOLD
                    or entry["product"] == "Unknown"
                ),
                ai_original=ai_original,
                admin_corrected=admin_corrected,
                suggested_reply=entry["suggested_reply"],
                key_issues=entry["key_issues"],
                status=status_val,
                processing_state=ProcessingState.DONE,
                prompt_version=settings.PROMPT_VERSION,
                stt_model=f"{settings.STT_PROVIDER}:{settings.WHISPER_MODEL}",
                llm_model=f"{settings.LLM_PROVIDER}:{settings.LLM_MODEL}",
                sla_due_at=sla_due_at,
                embedding=entry["vec"],
                created_at=created_at,
                updated_at=resolved_at or created_at,
                resolved_at=resolved_at,
            )
            db.add(complaint)
            db.flush()

            db.add(
                StatusHistory(
                    complaint_id=cid,
                    from_status=None,
                    to_status=ComplaintStatus.PENDING,
                    changed_by=None,
                    changed_at=created_at,
                )
            )
            if status_val in (ComplaintStatus.IN_PROGRESS, ComplaintStatus.RESOLVED):
                db.add(
                    StatusHistory(
                        complaint_id=cid,
                        from_status=ComplaintStatus.PENDING,
                        to_status=ComplaintStatus.IN_PROGRESS,
                        changed_by=admin_user.id if admin_user else None,
                        changed_at=created_at + timedelta(hours=2),
                    )
                )
            if status_val == ComplaintStatus.RESOLVED and resolved_at is not None:
                db.add(
                    StatusHistory(
                        complaint_id=cid,
                        from_status=ComplaintStatus.IN_PROGRESS,
                        to_status=ComplaintStatus.RESOLVED,
                        changed_by=admin_user.id if admin_user else None,
                        changed_at=resolved_at,
                    )
                )
            if admin_corrected:
                db.add(
                    AuditLog(
                        complaint_id=cid,
                        actor_id=admin_user.id if admin_user else None,
                        action="analysis_corrected",
                        changes={
                            "category": {
                                "old": "Manufacturing Issue",
                                "new": entry["category"].value,
                            }
                        },
                        created_at=created_at + timedelta(hours=1),
                    )
                )
            created += 1

        db.commit()

    return created, skipped


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed 25 realistic demo complaints.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete existing seed-* records first.",
    )
    args = parser.parse_args()
    created, skipped = seed_complaints(reset=args.reset)
    print(f"Seed complete: created={created}, skipped={skipped}")


if __name__ == "__main__":
    main()
