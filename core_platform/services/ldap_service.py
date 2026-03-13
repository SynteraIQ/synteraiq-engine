"""
LDAP Authentication Service

Verifies user credentials against an LDAP/AD directory using ldap3, or via an
external HTTP API (e.g. GHIAL LDAP gateway). Supports direct bind (userPrincipalName-style)
or search-then-bind for ldap3. Returns user attributes (email, first_name, last_name)
for provisioning/lookup.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from core_platform.config import settings

logger = logging.getLogger(__name__)


def _is_external_api_configured() -> bool:
    """Return True if LDAP auth is enabled and external API mode is configured."""
    if not getattr(settings, "LDAP_AUTH_ENABLED", False):
        return False
    if not getattr(settings, "LDAP_USE_EXTERNAL_API", False):
        return False
    url = getattr(settings, "LDAP_EXTERNAL_API_URL", None)
    return bool(url and url.strip())


def _is_ldap_configured() -> bool:
    """Return True if LDAP auth is enabled and required settings are present."""
    if not getattr(settings, "LDAP_AUTH_ENABLED", False):
        return False
    if _is_external_api_configured():
        return True
    uri = getattr(settings, "LDAP_SERVER_URI", None)
    base_dn = getattr(settings, "LDAP_BASE_DN", None)
    if not uri or not base_dn:
        return False
    # Direct bind: need template. Search+bind: need BIND_DN and filter.
    direct = getattr(settings, "LDAP_DIRECT_BIND_TEMPLATE", None)
    if direct:
        return True
    bind_dn = getattr(settings, "LDAP_BIND_DN", None)
    search_filter = getattr(settings, "LDAP_USER_SEARCH_FILTER", None)
    return bool(bind_dn and search_filter and "{username}" in (search_filter or ""))


def _verify_via_external_api(identifier: str, password: str) -> Optional[Dict[str, Any]]:
    """
    Verify identifier/password via external LDAP gateway HTTP API (GET with query params).
    Returns same shape as ldap3 path: { email, first_name?, last_name?, display_name? }.
    Passwords are never logged. Use HTTPS in production.
    """
    url = getattr(settings, "LDAP_EXTERNAL_API_URL", "").strip()
    raw_timeout = getattr(settings, "LDAP_EXTERNAL_API_TIMEOUT", 10)
    # Clamp timeout to avoid too short or excessively long waits (1–60 seconds)
    try:
        timeout = max(1, min(60, int(raw_timeout)))
    except (TypeError, ValueError):
        timeout = 10
    if not url:
        return None
    # Warn if using HTTP in production (URL may contain credentials in query string)
    if url.lower().startswith("http://"):
        logger.warning(
            "LDAP_EXTERNAL_API_URL uses HTTP; use HTTPS in production to protect credentials in transit"
        )
    try:
        import httpx
    except ImportError:
        logger.warning("httpx not available for LDAP external API")
        return None
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(
                url,
                params={"username": identifier, "password": password},
            )
        if resp.status_code < 200 or resp.status_code >= 300:
            logger.debug("LDAP external API returned non-2xx for identifier=%s", identifier[:3] + "***")
            return None
        data = resp.json() if resp.content else {}
        if not isinstance(data, dict):
            data = {}
        email = (
            data.get("email") or data.get("mail") or data.get("username")
            or (data.get("user", {}).get("email") if isinstance(data.get("user"), dict) else None)
            or identifier
        )
        first_name = (
            data.get("first_name") or data.get("firstName") or data.get("givenName")
            or (data.get("user", {}).get("first_name") if isinstance(data.get("user"), dict) else None)
        )
        last_name = (
            data.get("last_name") or data.get("lastName") or data.get("sn")
            or (data.get("user", {}).get("last_name") if isinstance(data.get("user"), dict) else None)
        )
        if isinstance(email, str):
            email = email.strip() or identifier
        else:
            email = str(identifier)
        fn = (first_name.strip() if isinstance(first_name, str) and first_name else None) or None
        ln = (last_name.strip() if isinstance(last_name, str) and last_name else None) or None
        return _attrs_from_identifier(email, fn, ln, identifier)
    except Exception as e:
        # Do not log exception message: it may contain URL with password in query params
        logger.debug("LDAP external API request failed: %s", type(e).__name__)
        return None


def verify_credentials(identifier: str, password: str) -> Optional[Dict[str, Any]]:
    """
    Verify identifier/password against LDAP and return user attributes on success.

    identifier: value from login form (email or username; config decides usage).
    password: user password (never logged).

    Returns:
        On success: dict with at least 'email', and optionally 'first_name', 'last_name', 'display_name'.
        On failure: None.
    """
    if not _is_ldap_configured():
        logger.debug("LDAP auth not configured or disabled, skipping LDAP verify")
        return None

    if not identifier or not password:
        return None

    if _is_external_api_configured():
        return _verify_via_external_api(identifier, password)

    try:
        import ldap3
        from ldap3 import ALL, Connection, Server, SUBTREE
        from ldap3.core.exceptions import LDAPException
    except ImportError as e:
        logger.warning("ldap3 not available: %s", e)
        return None

    server_uri = settings.LDAP_SERVER_URI
    base_dn = settings.LDAP_BASE_DN
    connect_timeout = getattr(settings, "LDAP_CONNECT_TIMEOUT", 10)
    receive_timeout = getattr(settings, "LDAP_RECEIVE_TIMEOUT", 10)
    attr_email = getattr(settings, "LDAP_USER_ATTRIBUTE_EMAIL", "mail") or "mail"
    attr_first = getattr(settings, "LDAP_USER_ATTRIBUTE_FIRST_NAME", "givenName")
    attr_last = getattr(settings, "LDAP_USER_ATTRIBUTE_LAST_NAME", "sn")

    # Normalize identifier for filter (escape for LDAP)
    safe_id = identifier.replace("\\", "\\\\").replace("*", "\\2a").replace("(", "\\28").replace(")", "\\29")

    server = Server(
        server_uri,
        get_info=ALL,
        connect_timeout=connect_timeout,
        receive_timeout=receive_timeout,
    )

    direct_template = getattr(settings, "LDAP_DIRECT_BIND_TEMPLATE", None)
    if direct_template:
        return _verify_direct_bind(
            server=server,
            base_dn=base_dn,
            identifier=identifier,
            password=password,
            direct_template=direct_template,
            attr_email=attr_email,
            attr_first=attr_first,
            attr_last=attr_last,
            safe_id=safe_id,
        )
    return _verify_search_bind(
        server=server,
        base_dn=base_dn,
        identifier=identifier,
        password=password,
        safe_id=safe_id,
        attr_email=attr_email,
        attr_first=attr_first,
        attr_last=attr_last,
    )


def _verify_direct_bind(
    server,
    base_dn: str,
    identifier: str,
    password: str,
    direct_template: str,
    attr_email: str,
    attr_first: Optional[str],
    attr_last: Optional[str],
    safe_id: str,
) -> Optional[Dict[str, Any]]:
    """Bind as user using LDAP_DIRECT_BIND_TEMPLATE, then search for attributes."""
    from ldap3 import Connection, SUBTREE
    from ldap3.core.exceptions import LDAPException

    # e.g. {username}@gmrgroup.int -> use identifier as username
    principal = direct_template.replace("{username}", identifier)
    conn = Connection(server, user=principal, password=password)
    try:
        if not conn.bind():
            logger.debug("LDAP direct bind failed for identifier=%s", identifier[:3] + "***")
            return None
        # Search to get mail, givenName, sn (bound as user, so we can search)
        search_filter = getattr(
            settings,
            "LDAP_USER_SEARCH_FILTER",
            "(&(objectClass=user)(sAMAccountName={username}))",
        )
        search_filter = (search_filter or "").replace("{username}", safe_id)
        attrs = [attr_email]
        if attr_first:
            attrs.append(attr_first)
        if attr_last:
            attrs.append(attr_last)
        conn.search(search_base=base_dn, search_filter=search_filter, search_scope=SUBTREE, attributes=attrs)
        if not conn.entries:
            logger.debug("LDAP direct bind ok but no entry found for filter")
            return _attrs_from_identifier(identifier, None, None, None)
        entry = conn.entries[0]
        email = _get_attr(entry, attr_email) or identifier
        first = _get_attr(entry, attr_first)
        last = _get_attr(entry, attr_last)
        return _attrs_from_identifier(email, first, last, identifier)
    except LDAPException as e:
        logger.warning("LDAP direct bind error: %s", e)
        return None
    finally:
        conn.unbind()


def _verify_search_bind(
    server,
    base_dn: str,
    identifier: str,
    password: str,
    safe_id: str,
    attr_email: str,
    attr_first: Optional[str],
    attr_last: Optional[str],
) -> Optional[Dict[str, Any]]:
    """Bind as service account, search for user, then bind as user to verify password."""
    from ldap3 import Connection, SUBTREE
    from ldap3.core.exceptions import LDAPException

    bind_dn = settings.LDAP_BIND_DN
    bind_password = settings.LDAP_BIND_PASSWORD or ""
    search_filter = (settings.LDAP_USER_SEARCH_FILTER or "").replace("{username}", safe_id)
    attrs = [attr_email, "distinguishedName"]
    if attr_first:
        attrs.append(attr_first)
    if attr_last:
        attrs.append(attr_last)

    conn = Connection(server, user=bind_dn, password=bind_password)
    try:
        if not conn.bind():
            logger.warning("LDAP service account bind failed")
            return None
        conn.search(search_base=base_dn, search_filter=search_filter, search_scope=SUBTREE, attributes=attrs)
        if not conn.entries:
            logger.debug("LDAP user not found for identifier=%s", identifier[:3] + "***")
            return None
        entry = conn.entries[0]
        user_dn = str(entry.entry_dn)
        email = _get_attr(entry, attr_email) or identifier
        first = _get_attr(entry, attr_first)
        last = _get_attr(entry, attr_last)
    finally:
        conn.unbind()

    # Verify password by binding as the user
    user_conn = Connection(server, user=user_dn, password=password)
    try:
        if not user_conn.bind():
            logger.debug("LDAP user bind (password verify) failed for identifier=%s", identifier[:3] + "***")
            return None
        return _attrs_from_identifier(email, first, last, identifier)
    except LDAPException as e:
        logger.warning("LDAP user bind error: %s", e)
        return None
    finally:
        user_conn.unbind()


def _get_attr(entry, attr: Optional[str]) -> Optional[str]:
    if not attr:
        return None
    val = getattr(entry, attr, None)
    if val is None:
        return None
    if hasattr(val, "value"):
        v = val.value
    elif isinstance(val, (list, tuple)) and val:
        v = val[0]
    else:
        v = val
    return str(v).strip() if v else None


def _attrs_from_identifier(
    email: str,
    first_name: Optional[str],
    last_name: Optional[str],
    identifier: str,
) -> Dict[str, Any]:
    result = {"email": email or identifier}
    if first_name:
        result["first_name"] = first_name
    if last_name:
        result["last_name"] = last_name
    if first_name or last_name:
        result["display_name"] = " ".join(filter(None, [first_name, last_name])).strip()
    return result


def resolve_identifier(identifier: str) -> Optional[Dict[str, Any]]:
    """
    Look up a user in the directory by identifier (email or employee/user ID) without
    verifying a password. Used for Add User flows where an admin needs to resolve a user
    ID to an actual email address before provisioning the account.

    For the external HTTP API path: sends the identifier as username with an empty password.
    Many LDAP gateways return user metadata (email, name) regardless of password on a 200.

    For the ldap3 path: performs a search-only bind (service account) without user auth.

    Returns:
        dict with at least 'email', and optionally 'first_name', 'last_name', 'display_name'.
        None if the identifier cannot be resolved or LDAP is not configured.
    """
    if not _is_ldap_configured():
        logger.debug("resolve_identifier: LDAP not configured")
        return None

    if not identifier:
        return None

    identifier = identifier.strip()

    if _is_external_api_configured():
        # Try external API — send empty password; many gateways return user info even on auth fail
        logger.info("[LDAP] resolve_identifier via external API for: %s", identifier[:3] + "***")
        return _verify_via_external_api(identifier, "")

    # ldap3 path: search-only using service account (no user password needed)
    try:
        import ldap3
        from ldap3 import ALL, Connection, Server, SUBTREE
        from ldap3.core.exceptions import LDAPException
    except ImportError as e:
        logger.warning("ldap3 not available: %s", e)
        return None

    server_uri = settings.LDAP_SERVER_URI
    base_dn = settings.LDAP_BASE_DN
    bind_dn = getattr(settings, "LDAP_BIND_DN", None)
    bind_password = getattr(settings, "LDAP_BIND_PASSWORD", None)
    connect_timeout = getattr(settings, "LDAP_CONNECT_TIMEOUT", 10)
    receive_timeout = getattr(settings, "LDAP_RECEIVE_TIMEOUT", 10)
    attr_email = getattr(settings, "LDAP_USER_ATTRIBUTE_EMAIL", "mail") or "mail"
    attr_first = getattr(settings, "LDAP_USER_ATTRIBUTE_FIRST_NAME", "givenName")
    attr_last = getattr(settings, "LDAP_USER_ATTRIBUTE_LAST_NAME", "sn")
    search_filter_template = getattr(
        settings, "LDAP_USER_SEARCH_FILTER", "(&(objectClass=user)(sAMAccountName={username}))"
    )

    if not bind_dn or not bind_password:
        logger.debug("resolve_identifier: ldap3 requires LDAP_BIND_DN and LDAP_BIND_PASSWORD for search")
        return None

    try:
        server = ldap3.Server(server_uri, get_info=ALL, connect_timeout=connect_timeout)
        conn = Connection(
            server, user=bind_dn, password=bind_password,
            receive_timeout=receive_timeout, auto_bind=True
        )
        search_filter = search_filter_template.replace("{username}", ldap3.utils.conv.escape_filter_chars(identifier))
        attrs = [a for a in [attr_email, attr_first, attr_last] if a]
        conn.search(base_dn, search_filter, search_scope=SUBTREE, attributes=attrs)
        if not conn.entries:
            logger.debug("[LDAP] resolve_identifier: no entry found for %s", identifier[:3] + "***")
            return None
        entry = conn.entries[0]
        email = _get_attr(entry, attr_email)
        fn = _get_attr(entry, attr_first) if attr_first else None
        ln = _get_attr(entry, attr_last) if attr_last else None
        if not email:
            return None
        logger.info("[LDAP] resolve_identifier: resolved %s → %s", identifier[:3] + "***", email)
        return _attrs_from_identifier(email, fn, ln, identifier)
    except Exception as e:
        logger.debug("resolve_identifier ldap3 failed: %s", type(e).__name__)
        return None
