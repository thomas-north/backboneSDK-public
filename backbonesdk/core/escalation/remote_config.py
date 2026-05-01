"""Remote provider config alias for Phase 10.

RemoteProviderConfig is the same type as RemoteFallbackConfig from
backbonesdk.core.config.  The alias keeps the escalation module's public
API stable while eliminating the duplicate type.
"""

from backbonesdk.core.config import RemoteFallbackConfig as RemoteProviderConfig

__all__ = ["RemoteProviderConfig"]
