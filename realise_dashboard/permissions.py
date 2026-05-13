from __future__ import annotations

from dataclasses import dataclass

from django.contrib.auth.models import AnonymousUser
from django.http import HttpRequest

from .models import RealiseAccessProfile


@dataclass(frozen=True)
class RealiseUserContext:
    username: str
    role: str
    type_filter: str
    can_edit: bool
    display_name: str

    def as_payload(self) -> dict[str, object]:
        return {
            "username": self.username,
            "role": self.role,
            "type_filter": self.type_filter,
            "can_edit": self.can_edit,
            "display_name": self.display_name or self.username,
        }


def user_context(request: HttpRequest) -> RealiseUserContext | None:
    user = getattr(request, "user", AnonymousUser())
    if not user or not user.is_authenticated:
        return None

    if user.is_superuser:
        return RealiseUserContext(
            username=user.username,
            role=RealiseAccessProfile.ROLE_ADMIN,
            type_filter="",
            can_edit=True,
            display_name=user.get_full_name() or user.username,
        )

    try:
        profile = user.realise_access
    except RealiseAccessProfile.DoesNotExist:
        role = RealiseAccessProfile.ROLE_ADMIN if user.is_staff else RealiseAccessProfile.ROLE_VIEWER
        return RealiseUserContext(
            username=user.username,
            role=role,
            type_filter="",
            can_edit=bool(user.is_staff),
            display_name=user.get_full_name() or user.username,
        )

    if not profile.is_active:
        role = RealiseAccessProfile.ROLE_ADMIN if user.is_staff else RealiseAccessProfile.ROLE_VIEWER
        return RealiseUserContext(
            username=user.username,
            role=role,
            type_filter="",
            can_edit=bool(user.is_staff),
            display_name=user.get_full_name() or user.username,
        )

    return RealiseUserContext(
        username=user.username,
        role=profile.role,
        type_filter=profile.type_filter,
        can_edit=profile.can_edit,
        display_name=profile.display_name or user.get_full_name() or user.username,
    )


def require_realise_user(request: HttpRequest) -> RealiseUserContext:
    context = user_context(request)
    if context is None:
        raise PermissionError("Control Center login required")
    return context


def require_target_editor(request: HttpRequest) -> RealiseUserContext:
    context = require_realise_user(request)
    if not context.can_edit:
        raise PermissionError("Only target editors can update Realise targets")
    return context
