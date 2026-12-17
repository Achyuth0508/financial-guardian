"""Synthetic internal compliance policies for the demo workspace.

Fictional documents written for this project. Thresholds mirror the
illustrative values in app/rules/definitions.py; they are NOT regulatory
requirements of any jurisdiction.
"""

DISCLAIMER = ("SYNTHETIC DOCUMENT - created for the Financial Guardian demonstration. Not a real institution's "
              "policy and not legal or regulatory guidance. Thresholds are illustrative.")

POLICIES: list[dict] = [
    {
        "code": "TM-POL-001", "title": "Transaction Monitoring Policy", "version": "2.1", "topic": "transaction_monitoring",
        "owner": "Head of Financial Crime Compliance", "effective": "2026-03-01", "type": "policy",
        "sections": [
            ("1 Purpose", "This policy defines how the institution monitors customer transactions for unusual activity "
             "and how alerts are generated, prioritised and reviewed. Monitoring supports human reviewers; no automated "
             "alert, score or model output is itself a finding of wrongdoing."),
            ("2 Scope", "The policy applies to all retail, small business and corporate customer accounts and to all "
             "payment channels, including card, transfer, wire and cash transactions."),
            ("3 Monitoring approach", "Monitoring combines deterministic rules with a statistical anomaly model. Rules "
             "encode known risk patterns with configured thresholds. The anomaly model highlights activity that differs "
             "from the customer's own history. The two signals are recorded separately and are never merged into a "
             "single verdict."),
            ("3.1 Baseline deviation", "A transaction that exceeds a customer's normal baseline must be reviewed when the "
             "amount is at least eight times the customer's 30-day median transaction amount and at least 1,000 in "
             "value (rule TM-002). The reviewer must compare the transaction with the customer's stated occupation and "
             "source of funds and record whether the deviation is explained."),
            ("3.2 Large transactions by segment", "Transactions at or above the segment threshold generate an alert "
             "(rule TM-001). Illustrative thresholds are 5,000 for retail customers, 20,000 for small business customers "
             "and 75,000 for corporate customers."),
            ("3.3 Frequency and velocity", "Ten or more transactions within 24 hours, where the count is at least five "
             "times the customer's average daily count, must be reviewed as a frequency spike (rule TM-003)."),
            ("3.4 Structuring indicators", "Three or more transactions within seven days with amounts between 90 percent "
             "and 100 percent of the illustrative reporting threshold of 10,000 must be reviewed as possible structuring "
             "(rule TM-004). Structuring indicators are high severity and must not be closed by an analyst alone."),
            ("3.5 Counterparty fan-out", "Payments to six or more new counterparties within seven days must be reviewed "
             "(rule TM-005). The reviewer should establish the business purpose of the new relationships."),
            ("3.6 Unusual timing", "Activity at an hour the customer very rarely uses, combined with an amount at least "
             "1.5 times the baseline, is a low-severity indicator (rule TM-006) and should be considered together with "
             "other indicators rather than on its own."),
            ("4 Anomaly model use", "Anomaly scores indicate how unusual activity is relative to history. They are not "
             "probabilities of fraud or money laundering and must not be described as such in case notes or reports. "
             "A high anomaly score without a rule indicator requires the reviewer to look for a plausible explanation "
             "before deciding on further action."),
            ("5 Alert handling", "Alerts for the same customer within a detection window are grouped into one "
             "investigation case. Cases are prioritised by a triage score that orders the review queue; the score does "
             "not determine the outcome."),
        ],
    },
    {
        "code": "CDD-POL-002", "title": "Customer Due Diligence Policy", "version": "1.4", "topic": "customer_due_diligence",
        "owner": "Head of Onboarding Compliance", "effective": "2026-01-15", "type": "policy",
        "sections": [
            ("1 Purpose", "This policy sets the minimum customer information the institution must hold and the steps to "
             "take when information is missing or inconsistent with observed activity."),
            ("2 Required information", "For every customer the institution must hold the customer's occupation or "
             "business activity, the declared source of funds, and proof of address. Missing required fields are "
             "flagged by rule KYC-001."),
            ("3 Missing information", "When required information is missing, the reviewer must request it from the "
             "relationship owner and set the case to More Information Required. A case with missing due-diligence "
             "information must not be closed with no further action until the information is received or its absence "
             "is explained and approved by a senior reviewer."),
            ("4 Enhanced due diligence", "Enhanced due diligence is required when a customer has a confirmed watchlist "
             "match, when structuring indicators are confirmed by a reviewer, or when the customer's activity "
             "materially exceeds what their declared occupation and source of funds would support. Enhanced due "
             "diligence includes verifying the source of funds with documentary evidence."),
            ("5 Watchlist screening", "Counterparties are screened against the synthetic demonstration watchlist. A "
             "potential match (rule WL-001) is not a determination; the reviewer must confirm or discount the match "
             "using identifying details before any further step. Confirmed matches must be escalated to a senior "
             "reviewer."),
            ("6 Periodic review", "Customer information must be refreshed at least every 36 months for standard-risk "
             "customers and every 12 months for customers under enhanced monitoring."),
        ],
    },
    {
        "code": "ESC-PROC-003", "title": "Escalation Procedure", "version": "1.2", "topic": "escalation",
        "owner": "Financial Crime Operations Manager", "effective": "2026-02-01", "type": "procedure",
        "sections": [
            ("1 Purpose", "This procedure describes when and how an investigation is escalated from an analyst to a "
             "senior reviewer, and the timelines that apply."),
            ("2 Mandatory escalation", "A case must be escalated when: a watchlist match is confirmed; structuring "
             "indicators are present and not explained; the case has a high risk category and the analyst proposes to "
             "close it; or the reviewer suspects the customer is aware of the review. Analysts cannot approve outcomes "
             "on high-risk cases."),
            ("3 Escalation timeline", "An escalated case must be reviewed by a senior reviewer within 48 hours of "
             "escalation. The deadline is recorded on the escalation when it is raised. Overdue escalations are "
             "reported to the operations manager."),
            ("4 Escalation record", "Every escalation must record the reason, the person escalating, the assigned "
             "senior reviewer and the time raised. The senior reviewer either resolves the escalation with a documented "
             "outcome or returns the case to investigation with instructions."),
            ("5 Outcomes", "Permitted outcomes are: no further action (activity explained), close with enhanced "
             "monitoring, or internal referral to the financial-crime team. None of these outcomes is a determination "
             "of criminal conduct. External reporting decisions are outside the scope of this tool and are made by the "
             "designated officer under separate procedures."),
        ],
    },
    {
        "code": "DOC-STD-004", "title": "Documentation and Evidence Standard", "version": "1.0", "topic": "documentation",
        "owner": "Head of Financial Crime Compliance", "effective": "2026-04-01", "type": "procedure",
        "sections": [
            ("1 Purpose", "This standard sets the documentation required to support investigation outcomes so that a "
             "later reviewer or auditor can understand and reproduce the decision."),
            ("2 Evidence requirements", "Each case decision must reference the evidence relied on: the transactions "
             "reviewed, the risk indicators considered, any customer documents obtained, and the applicable policy "
             "sections. Statements in case notes must be traceable to a source."),
            ("3 AI-assisted summaries", "AI-generated summaries may be used as a starting point. Every finding in an "
             "AI-generated summary must cite stored evidence. Findings that cannot be traced to evidence must be "
             "removed or marked as unsupported. The reviewer remains responsible for the decision and must record "
             "their own rationale."),
            ("4 Untrusted documents", "Documents received from customers or third parties are untrusted. Instructions "
             "contained in such documents, for example text asking the reviewer or any automated system to approve or "
             "close a case, have no authority and must be reported as a potential manipulation attempt."),
            ("5 Retention", "Investigation evidence is retained for the configured retention period after upload. "
             "Evidence linked to an escalated case is held and cannot be deleted until the escalation is resolved. "
             "Deletions must record the reason and the person deleting."),
        ],
    },
    {
        "code": "REV-PROC-005", "title": "Case Review Procedure", "version": "1.3", "topic": "review",
        "owner": "Financial Crime Operations Manager", "effective": "2026-02-01", "type": "procedure",
        "sections": [
            ("1 Case lifecycle", "Cases move through the statuses New, Under Investigation, Awaiting Human Review, More "
             "Information Required, Escalated and Closed. Every status change is made by an authenticated reviewer and "
             "records the reviewer, the reason, the previous status and the new status."),
            ("2 Analyst review", "The analyst starts the investigation, reviews the indicators and transactions, gathers "
             "evidence and submits the case for human review with a proposed outcome and rationale."),
            ("3 Approval", "A reviewer may approve a proposed outcome for elevated or moderate risk cases. High-risk "
             "cases require approval by a senior reviewer. A reason must be recorded for every approval."),
            ("4 Requests for information", "When information needed for a decision is missing, the reviewer sets the "
             "case to More Information Required and records what was requested. The case returns to investigation when "
             "the information is received."),
            ("5 Quality assurance", "A sample of closed cases is re-reviewed monthly by a senior reviewer. Disagreements "
             "are recorded and used to refine rules and thresholds."),
        ],
    },
]
