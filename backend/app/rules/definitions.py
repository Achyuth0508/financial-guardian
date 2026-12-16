"""Default rule catalogue.

Thresholds are ILLUSTRATIVE values chosen for the synthetic demo dataset.
They are not regulatory requirements. Admins can change `config` and
`enabled` per rule; the engine reads the stored configuration.
"""

DEFAULT_RULES: list[dict] = [
    {
        "id": "TM-001", "name": "Large transaction for customer segment", "severity": "medium", "scope": "transaction",
        "description": "Transaction amount meets or exceeds the configured threshold for the customer's segment.",
        "config": {"thresholds_by_segment": {"retail": 5000, "small_business": 20000, "corporate": 75000}},
    },
    {
        "id": "TM-002", "name": "Deviation from customer baseline", "severity": "high", "scope": "transaction",
        "description": "Amount is a large multiple of the customer's 30-day median and above a minimum value.",
        "config": {"min_ratio": 8.0, "min_amount": 1000},
    },
    {
        "id": "TM-003", "name": "Transaction frequency spike", "severity": "medium", "scope": "transaction",
        "description": "Number of transactions in 24 hours is far above the customer's daily average.",
        "config": {"min_count_24h": 10, "min_count_ratio": 5.0},
    },
    {
        "id": "TM-004", "name": "Repeated amounts just below reporting threshold", "severity": "high", "scope": "transaction",
        "description": "Several transactions within 7 days fall just under the illustrative reporting threshold.",
        "config": {"reporting_threshold": 10000, "band_lower_fraction": 0.9, "min_occurrences_7d": 3},
    },
    {
        "id": "TM-005", "name": "Counterparty fan-out", "severity": "medium", "scope": "transaction",
        "description": "Many new counterparties paid within a 7-day window.",
        "config": {"min_new_counterparties_7d": 6},
    },
    {
        "id": "TM-006", "name": "Unusual time of activity", "severity": "low", "scope": "transaction",
        "description": "Transaction at an hour this customer very rarely transacts, with an elevated amount.",
        "config": {"min_hour_rarity": 0.97, "min_amount_ratio": 1.5},
    },
    {
        "id": "WL-001", "name": "Synthetic watchlist match", "severity": "high", "scope": "transaction",
        "description": "Counterparty appears on the synthetic demo watchlist. A match requires human review; it is not a determination.",
        "config": {},
    },
    {
        "id": "KYC-001", "name": "Missing required customer information", "severity": "medium", "scope": "customer",
        "description": "One or more required customer due-diligence fields are missing.",
        "config": {"required_fields": ["occupation", "source_of_funds", "address_proof"]},
    },
]

SEVERITY_WEIGHT = {"high": 1.0, "medium": 0.6, "low": 0.3}

# Rules that describe statistical behaviour and are therefore comparable with
# the anomaly model in evaluation. WL-001 (list match) and KYC-001 (missing
# data) answer different questions and are excluded from that comparison.
BEHAVIOURAL_RULES = {"TM-001", "TM-002", "TM-003", "TM-004", "TM-005", "TM-006"}
