"""AlphaScanner: research tooling for Telegram crypto calls.

Pipeline: collector -> parser -> scoring -> paper / replay. Live execution
(``alphascanner.exec``) exists only as an interface with hard limits and a
dry-run provider; it is disabled by default.
"""

__version__ = "0.1.0"
