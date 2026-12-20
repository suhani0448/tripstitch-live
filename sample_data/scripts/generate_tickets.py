from pathlib import Path
from fpdf import FPDF
from fpdf.enums import XPos, YPos

OUTPUT_DIR = Path(__file__).resolve().parents[1] / "tickets"


def build_ticket_pdf(
    filename: str,
    header: str,
    subheader: str,
    sections: list[tuple[str, list[str]]],
) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # Header banner
    pdf.set_fill_color(24, 39, 75)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(0, 12, f"  {header}", fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.set_fill_color(235, 240, 248)
    pdf.set_text_color(30, 41, 59)
    pdf.set_font("Helvetica", "I", 10)
    pdf.cell(0, 8, f"  {subheader}", fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(5)

    # Ticket body sections
    for section_title, lines in sections:
        pdf.set_text_color(24, 39, 75)
        pdf.set_font("Helvetica", "B", 11)
        pdf.cell(0, 8, section_title, border="B", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(2)

        pdf.set_text_color(15, 23, 42)
        pdf.set_font("Helvetica", "", 10)
        for line in lines:
            pdf.cell(0, 6.5, line, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(4)

    output_path = OUTPUT_DIR / filename
    pdf.output(str(output_path))
    return output_path


def generate_all_tickets() -> list[Path]:
    tickets = [
        # 1. Leg 1: Morning Train (Jaipur -> New Delhi) with realistic fake PII
        (
            "01_train_jaipur_delhi.pdf",
            "IRCTC ELECTRONIC RESERVATION SLIP (ERS)",
            "Synthetic Test Document - Do Not Use for Actual Travel",
            [
                (
                    "Booking & Passenger Details (Contains Synthetic PII for Redaction Tests)",
                    [
                        "PNR Number: 8429105621 | Transaction ID: 100004928172",
                        "Passenger Name: Rohan Sharma | Age/Gender: 24/M | Seat: C4 / 22 (Window)",
                        "Contact Mobile: +91-9876543210 | Email: rohan.sharma.test@example.com",
                        "Government ID: AADHAAR XXXX-XXXX-9012 | Payment: UPI ****4821",
                    ],
                ),
                (
                    "Journey Schedule",
                    [
                        "Carrier: Indian Railways | Train Number: 12015 (Ajmer - New Delhi Shatabdi)",
                        "Mode: Train | Class / Fare Tier: AC Chair Car (CC)",
                        "Origin Station: Jaipur Junction (JP) | Departure: 2026-12-20 06:00 IST",
                        "Destination Station: New Delhi (NDLS) | Arrival: 2026-12-20 10:30 IST",
                        "Reporting Cutoff: 20 minutes prior to departure",
                        "Support Email: care@irctc.co.in",
                    ],
                ),
            ],
        ),
        # 2. Leg 2: Afternoon Flight (New Delhi T1 -> Kochi) with Saver Fare & Cutoff
        (
            "02_flight_delhi_kochi.pdf",
            "INDIGO E-TICKET ITINERARY RECEIPT",
            "Synthetic Test Document - Do Not Use for Actual Travel",
            [
                (
                    "Passenger & Booking Reference (Contains Synthetic PII for Redaction Tests)",
                    [
                        "Booking Reference (PNR): K8L92P | Ticket Status: CONFIRMED",
                        "Passenger: MR. ROHAN SHARMA | Frequent Flyer: 6E-998877",
                        "Phone: +91-9876543210 | Email: rohan.sharma.test@example.com",
                        "Paid By: VISA Credit Card ending 4242 | Total Paid: INR 6,450",
                    ],
                ),
                (
                    "Flight Segment Details",
                    [
                        "Carrier: IndiGo | Flight Number: 6E-204 | Mode: Flight",
                        "Fare Type: Saver Fare (Non-Refundable / Standard Change Fees Apply)",
                        "Origin: New Delhi Indira Gandhi Intl (DEL-T1) | Departure: 2026-12-20 14:00 IST",
                        "Destination: Cochin International Airport (COK) | Arrival: 2026-12-20 17:15 IST",
                        "Baggage Drop & Check-in Cutoff: 60 minutes prior to departure (13:00 IST)",
                        "Airline Support Email: customer.relations@goindigo.in",
                    ],
                ),
            ],
        ),
        # 3. Leg 3: Evening Hotel Check-in (Kochi Transit Hotel) with strict 20:00 cutoff
        (
            "03_hotel_kochi_transit.pdf",
            "KOCHI TRANSIT HOTEL - RESERVATION VOUCHER",
            "Synthetic Test Document - Do Not Use for Actual Stay",
            [
                (
                    "Guest Information (Contains Synthetic PII for Redaction Tests)",
                    [
                        "Confirmation Number: HTL-4410 | Booking Channel: Direct Web",
                        "Primary Guest: Rohan Sharma | Guests: 1 Adult",
                        "Guest Phone: +91-9876543210 | Guest Email: rohan.sharma.test@example.com",
                    ],
                ),
                (
                    "Stay & Late Check-In Rules",
                    [
                        "Carrier / Property: Kochi Transit Hotel | Mode: Hotel",
                        "Service Reference: HTL-COK-DELUXE | Location Code: COK",
                        "Rate Plan / Fare Tier: Prepaid Room Only",
                        "Check-In Window: 2026-12-20 18:00 IST to 2026-12-20 20:00 IST",
                        "Check-Out: 2026-12-21 11:00 IST",
                        "No-Show Policy: Rooms not claimed by 20:00 IST without prior notice are released.",
                        "Front Desk Support Email: frontdesk@kochitransithotel.example.com",
                    ],
                ),
            ],
        ),
        # 4. Edge-Case Ticket: Overnight Multi-Leg Connection (23:45 -> 01:30 next day)
        (
            "04_edgecase_overnight_multileg.pdf",
            "COMBINED ITINERARY - OVERNIGHT CONNECTION TEST",
            "Synthetic Edge-Case Document (Tests Multi-Leg Extraction & Midnight UTC Math)",
            [
                (
                    "Traveler Reference (Contains Synthetic PII for Redaction Tests)",
                    [
                        "Booking PNR: Z9M41Q | Traveler: Priya Verma",
                        "Contact: +91-9123456789 | Email: priya.verma.test@example.com",
                    ],
                ),
                (
                    "Leg A - Late Night Train",
                    [
                        "Carrier: Indian Railways | Train Number: 12951 (Mumbai Rajdhani)",
                        "Mode: Train | Fare Tier: 2A AC Tier",
                        "Origin: Kota Junction (KOTA) | Departure: 2026-12-22 18:10 IST",
                        "Destination: New Delhi (NDLS) | Arrival: 2026-12-22 23:45 IST",
                    ],
                ),
                (
                    "Leg B - Early Morning Red-Eye Flight (Next Calendar Day)",
                    [
                        "Carrier: Air India | Flight Number: AI-805 | Mode: Flight",
                        "Fare Tier: Economy Flex",
                        "Origin: New Delhi Terminal 3 (DEL-T3) | Departure: 2026-12-23 01:30 IST",
                        "Destination: Bengaluru Kempegowda Intl (BLR) | Arrival: 2026-12-23 04:15 IST",
                        "Airline Support Email: contactus@airindia.com",
                    ],
                ),
            ],
        ),
    ]

    generated_paths = []
    for filename, header, subheader, sections in tickets:
        path = build_ticket_pdf(filename, header, subheader, sections)
        generated_paths.append(path)
    return generated_paths


if __name__ == "__main__":
    paths = generate_all_tickets()
    print(f"Generated {len(paths)} synthetic ticket PDFs in {OUTPUT_DIR}:")
    for p in paths:
        print(f" - {p.name} ({p.stat().st_size:,} bytes)")
