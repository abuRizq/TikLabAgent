"""Router identity and fingerprinting."""

import hashlib

from pydantic import BaseModel, computed_field


class RouterIdentity(BaseModel):
    """Router fingerprint for identity verification."""

    identity: str
    serial_number: str | None = None
    board_name: str | None = None
    version: str
    architecture: str | None = None

    @computed_field
    @property
    def fingerprint(self) -> str:
        """SHA-256 fingerprint of identity fields."""
        data = f"{self.identity}:{self.serial_number}:{self.board_name}:{self.version}"
        return hashlib.sha256(data.encode()).hexdigest()
