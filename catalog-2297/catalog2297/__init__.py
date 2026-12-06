"""Public-catalog collation rules for exercise 2297.

The package models the narrow rule in the task statement: a missing late
original blocks only entries that require it; an independently identifiable
outer contour can be published as a scoped ordinary entry; a same-format local
alias is not a complete receipt; and the two-society common number can only
be used by a whole-image joint record in the single joint volume.
"""

from .core import (
    CatalogRuleError,
    PublicationBlocked,
    evaluate_entry,
    issue_reader_citation,
    load_case,
    publish_entry,
    query_citation,
    register_comparison_work,
    run_scenario,
    verify_chain,
    write_report_outputs,
)

__all__ = [
    "CatalogRuleError",
    "PublicationBlocked",
    "evaluate_entry",
    "issue_reader_citation",
    "load_case",
    "publish_entry",
    "query_citation",
    "register_comparison_work",
    "run_scenario",
    "verify_chain",
    "write_report_outputs",
]

__version__ = "0.1.0"
