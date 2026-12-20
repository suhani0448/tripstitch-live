from dataclasses import dataclass

# Default reporting/check-in cutoffs (minutes prior to scheduled_dep_utc)
# Note: Hotel legs store the late check-in cutoff itself as scheduled_dep_utc, so overhead is 0.
DEFAULT_MODE_CUTOFF_MINS: dict[str, int] = {
    "flight": 60,
    "train": 20,
    "bus": 15,
    "hotel": 0,
}

# Realistic ground transit times (minutes) between major Indian rail, air, and city hubs.
# Stored once per pair; lookup checks both directions automatically.
HUB_TRANSFER_MINUTES: dict[tuple[str, str], tuple[int, str]] = {
    # Delhi NCR (Rail <-> Airport Terminals)
    ("NDLS", "DEL-T1"): (65, "New Delhi Station to IGI Terminal 1 via metro/cab"),
    ("NDLS", "DEL-T2"): (60, "New Delhi Station to IGI Terminal 2 via Airport Express + shuttle"),
    ("NDLS", "DEL-T3"): (55, "New Delhi Station to IGI Terminal 3 via Airport Express Metro"),
    ("NDLS", "DEL"): (60, "New Delhi Station to IGI Airport"),
    ("NZM", "DEL-T1"): (60, "Hazrat Nizamuddin Station to IGI Terminal 1"),
    ("NZM", "DEL-T3"): (65, "Hazrat Nizamuddin Station to IGI Terminal 3"),
    ("DLI", "DEL-T3"): (70, "Old Delhi Station to IGI Terminal 3"),
    # Delhi Inter-Terminal Transfers
    ("DEL-T1", "DEL-T2"): (35, "IGI Terminal 1 to Terminal 2 shuttle + security"),
    ("DEL-T1", "DEL-T3"): (35, "IGI Terminal 1 to Terminal 3 shuttle + security"),
    ("DEL-T2", "DEL-T3"): (20, "IGI Terminal 2 to Terminal 3 walkway + security"),
    # Mumbai
    ("CSMT", "BOM-T1"): (65, "Mumbai CSMT to BOM Terminal 1"),
    ("CSMT", "BOM-T2"): (70, "Mumbai CSMT to BOM Terminal 2"),
    ("MMCT", "BOM-T2"): (60, "Mumbai Central to BOM Terminal 2"),
    ("LTT", "BOM-T2"): (45, "Lokmanya Tilak Terminus to BOM Terminal 2"),
    ("BOM-T1", "BOM-T2"): (35, "Mumbai Airport Terminal 1 to Terminal 2 transfer"),
    # Bengaluru
    ("SBC", "BLR"): (75, "KSR Bengaluru Station to Kempegowda Intl Airport"),
    ("YPR", "BLR"): (65, "Yesvantpur Station to Kempegowda Intl Airport"),
    ("SMVB", "BLR"): (65, "SMVT Bengaluru to Kempegowda Intl Airport"),
    # Chennai, Hyderabad, Kolkata, Jaipur, Kochi
    ("MAS", "MAA"): (55, "Chennai Central to Chennai Airport via Metro"),
    ("SC", "HYD"): (75, "Secunderabad Station to Rajiv Gandhi Intl Airport"),
    ("HWH", "CCU"): (65, "Howrah Station to Kolkata Airport"),
    ("JP", "JAI"): (40, "Jaipur Junction to Jaipur Airport"),
    ("ERS", "COK"): (65, "Ernakulam Junction to Cochin Intl Airport"),
    ("AWY", "COK"): (35, "Aluva Station to Cochin Intl Airport"),
}

DEFAULT_INTER_TERMINAL_MINS = 35
DEFAULT_SAME_TERMINAL_FLIGHT_MINS = 30
DEFAULT_SAME_AIRPORT_GENERIC_FLIGHT_MINS = 45
DEFAULT_SAME_STATION_TRANSIT_MINS = 15
DEFAULT_FLIGHT_TO_HOTEL_MINS = 45
DEFAULT_GROUND_TO_HOTEL_MINS = 30
DEFAULT_UNKNOWN_CROSS_HUB_MINS = 60


@dataclass(frozen=True)
class TransferEstimate:
    from_code: str
    to_code: str
    transfer_mins: int
    cutoff_mins: int
    source: str
    notes: str

    @property
    def total_required_mins(self) -> int:
        return self.transfer_mins + self.cutoff_mins


def _normalize_code(code: str) -> str:
    return code.strip().upper()


def _hub_prefix(code: str) -> str:
    """Extract base airport/city prefix (e.g., 'DEL-T1' -> 'DEL')."""
    return code.split("-", 1)[0]


def get_mode_cutoff_mins(next_mode: str, explicit_cutoff_mins: int | None = None) -> int:
    """Return check-in/reporting cutoff minutes for the upcoming travel leg."""
    if explicit_cutoff_mins is not None and explicit_cutoff_mins >= 0:
        return explicit_cutoff_mins
    return DEFAULT_MODE_CUTOFF_MINS.get(next_mode.strip().lower(), 30)


def estimate_transfer(
    arrival_code: str,
    next_origin_code: str,
    prev_mode: str,
    next_mode: str,
    explicit_cutoff_mins: int | None = None,
) -> TransferEstimate:
    """
    Calculate deterministic ground transfer time + upcoming carrier check-in cutoff
    between two consecutive legs.
    """
    arr = _normalize_code(arrival_code)
    dep = _normalize_code(next_origin_code)
    prev_m = prev_mode.strip().lower()
    next_m = next_mode.strip().lower()
    cutoff = get_mode_cutoff_mins(next_m, explicit_cutoff_mins)

    # 1. Exact directed or reverse hub-pair match
    if (arr, dep) in HUB_TRANSFER_MINUTES:
        mins, notes = HUB_TRANSFER_MINUTES[(arr, dep)]
        return TransferEstimate(arr, dep, mins, cutoff, "hub_matrix", notes)

    if (dep, arr) in HUB_TRANSFER_MINUTES:
        mins, notes = HUB_TRANSFER_MINUTES[(dep, arr)]
        return TransferEstimate(arr, dep, mins, cutoff, "hub_matrix_reverse", f"Reverse route: {notes}")

    # 2. Same-location transitions (mode-aware)
    if arr == dep:
        if next_m == "hotel":
            if prev_m == "flight":
                return TransferEstimate(
                    arr,
                    dep,
                    DEFAULT_FLIGHT_TO_HOTEL_MINS,
                    cutoff,
                    "same_city_flight_to_hotel",
                    "Airport deplaning, baggage claim, and local transfer to hotel",
                )
            return TransferEstimate(
                arr,
                dep,
                DEFAULT_GROUND_TO_HOTEL_MINS,
                cutoff,
                "same_city_ground_to_hotel",
                "Station exit and local cab transfer to hotel",
            )

        if prev_m == "flight" and next_m == "flight":
            if "-" in arr:
                return TransferEstimate(
                    arr,
                    dep,
                    DEFAULT_SAME_TERMINAL_FLIGHT_MINS,
                    cutoff,
                    "same_terminal_flight",
                    "Same-terminal baggage reclaim and transfer",
                )
            return TransferEstimate(
                arr,
                dep,
                DEFAULT_SAME_AIRPORT_GENERIC_FLIGHT_MINS,
                cutoff,
                "same_airport_generic_flight",
                "Same-airport transfer (terminal unspecified; conservative buffer)",
            )

        return TransferEstimate(
            arr,
            dep,
            DEFAULT_SAME_STATION_TRANSIT_MINS,
            cutoff,
            "same_station_platform",
            "Same station platform or boarding bay change",
        )

    # 3. Same-airport inter-terminal transfer (e.g., HYD-T1 -> HYD-T2 or DEL-T1 -> DEL-T3)
    if _hub_prefix(arr) == _hub_prefix(dep):
        if next_m == "hotel":
            mins = DEFAULT_FLIGHT_TO_HOTEL_MINS if prev_m == "flight" else DEFAULT_GROUND_TO_HOTEL_MINS
            return TransferEstimate(
                arr,
                dep,
                mins,
                cutoff,
                "same_hub_to_hotel",
                "Local hub transfer to hotel",
            )
        return TransferEstimate(
            arr,
            dep,
            DEFAULT_INTER_TERMINAL_MINS,
            cutoff,
            "inter_terminal_default",
            "Inter-terminal shuttle and security re-entry",
        )

    # 4. Safe fallback for unmapped cross-hub routes
    return TransferEstimate(
        arr,
        dep,
        DEFAULT_UNKNOWN_CROSS_HUB_MINS,
        cutoff,
        "default_fallback",
        f"Conservative cross-hub estimate ({arr} to {dep} not in static matrix)",
    )
