from dataclasses import dataclass, field
from enum import StrEnum


class UserRole(StrEnum):
    EMPLOYEE = "employee"
    ADMIN = "admin"


@dataclass(frozen=True)
class User:
    id: int
    username: str
    password_hash: str = field(repr=False)
    role: UserRole
