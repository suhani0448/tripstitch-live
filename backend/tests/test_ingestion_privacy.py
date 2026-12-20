import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))

import pytest
from app.services.pdf_extractor import (
    MAX_PDF_BYTES,
    TicketValidationError,
    extract_pdf_in_memory,
)
from app.services.pii_redactor import redact_ticket_pii

TICKETS_DIR = ROOT_DIR / "sample_data" / "tickets"


def test_all_synthetic_tickets_redact_pii_and_preserve_schedule():
    test_cases = [
        (
            "01_train_jaipur_delhi.pdf",
            ["Rohan Sharma", "8429105621", "100004928172", "9876543210", "rohan.sharma.test@example.com", "9012", "4821"],
            ["12015", "JP", "NDLS", "2026-12-20", "06:00", "10:30", "care@irctc.co.in"],
        ),
        (
            "02_flight_delhi_kochi.pdf",
            ["Rohan Sharma", "ROHAN SHARMA", "K8L92P", "6E-998877", "9876543210", "rohan.sharma.test@example.com", "4242"],
            ["6E-204", "DEL-T1", "COK", "2026-12-20", "14:00", "17:15", "Saver Fare", "customer.relations@goindigo.in"],
        ),
        (
            "03_hotel_kochi_transit.pdf",
            ["Rohan Sharma", "HTL-4410", "9876543210", "rohan.sharma.test@example.com"],
            ["Kochi Transit Hotel", "HTL-COK-DELUXE", "20:00", "Prepaid Room Only", "frontdesk@kochitransithotel.example.com"],
        ),
        (
            "04_edgecase_overnight_multileg.pdf",
            ["Priya Verma", "Z9M41Q", "9123456789", "priya.verma.test@example.com"],
            ["12951", "AI-805", "KOTA", "NDLS", "DEL-T3", "BLR", "23:45", "01:30", "contactus@airindia.com"],
        ),
    ]

    for filename, forbidden_pii, required_schedule in test_cases:
        pdf_bytes = (TICKETS_DIR / filename).read_bytes()
        extracted = extract_pdf_in_memory(pdf_bytes)

        assert extracted.page_count == 1
        assert len(extracted.file_sha256) == 64

        result = redact_ticket_pii(extracted.raw_text)

        for secret in forbidden_pii:
            assert secret not in result.sanitized_text, (
                f"PII LEAK in {filename}: found '{secret}'"
            )

        for field in required_schedule:
            assert field in result.sanitized_text, (
                f"OVER-REDACTION in {filename}: missing required field '{field}'"
            )


def test_rejects_disguised_executable_by_magic_bytes():
    fake_exe_renamed_as_pdf = b"MZ\x90\x00\x03\x00\x00\x00This program cannot be run in DOS mode"
    with pytest.raises(TicketValidationError, match="Invalid file format"):
        extract_pdf_in_memory(fake_exe_renamed_as_pdf)


def test_rejects_oversized_file():
    oversized_payload = b"%PDF-1.7\n" + (b"A" * (MAX_PDF_BYTES + 1))
    with pytest.raises(TicketValidationError, match="maximum allowed size"):
        extract_pdf_in_memory(oversized_payload)


def test_rejects_empty_file():
    with pytest.raises(TicketValidationError, match="empty"):
        extract_pdf_in_memory(b"")
