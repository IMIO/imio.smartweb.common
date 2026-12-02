# -*- coding: utf-8 -*-

from plone import api
from plone.app.caching.interfaces import IETagValue
from plone.registry.interfaces import IRegistry
from urllib.parse import urlparse
from zope.component import adapter
from zope.component import queryUtility
from zope.interface import implementer
from zope.interface import Interface

import logging
import os
import requests
import time
import transaction

logger = logging.getLogger("imio.smartweb.common")

BAN_TIMEOUT = 5

# CACHING_SERVERS_TYPE value for the cloud-vinyl operator's invalidation proxy
# (https://bluedynamics.github.io/cloud-vinyl/). Any other value: Puppet's
# Varnish, which turns a "BAN /<path>" into a ban expression itself.
CLOUD_VINYL = "cloud-vinyl"

# Registry attribute holding the time of the site's last BAN, used as ETag
_LAST_BAN = "__IMIO_SMARTWEB_LAST_BAN"


def ban_physicalpath(request, physical_path):
    portal = api.portal.get()
    caching_servers = os.environ.get("CACHING_SERVERS", "").split(" ")
    website_hostname = (
        os.environ.get("WEBSITE_HOSTNAME", "") or urlparse(portal.absolute_url()).netloc
    )
    headers = {"Host": website_hostname}
    portal_path = portal.getPhysicalPath()
    path = "/".join(physical_path[len(portal_path) :])
    # The banned pages show content outside their own validators (messages,
    # footer, hero banner): change their ETag so browsers don't get a 304
    registry = queryUtility(IRegistry)
    if registry is not None:
        setattr(registry, _LAST_BAN, time.time())
    # Ban once the change is committed: a request served before the commit
    # would put the old content back in the cache
    if os.environ.get("CACHING_SERVERS_TYPE") == CLOUD_VINYL:
        expression = vinyl_ban_expression(website_hostname, "/".join(portal_path), path)
        transaction.get().addAfterCommitHook(
            _send_vinyl_bans, args=(caching_servers, expression)
        )
        return
    transaction.get().addAfterCommitHook(
        _send_bans, args=(caching_servers, website_hostname, headers, path)
    )


def vinyl_ban_expression(website_hostname, portal_path, path):
    """Ban expression for the pages under ``path`` (the whole site when empty).

    The cache stores each page's URL in ``x-url`` as Traefik's Virtual Host
    Monster middleware rewrote it (helm-plone ``templates/middleware.yaml``),
    e.g. ``/VirtualHostBase/https/www.commune.be:443/Plone/VirtualHostRoot/news``.
    The host is matched in that URL: the proxy takes a single clause, no ``&&``.
    """
    url = (
        f"^/VirtualHostBase/[^/]+/{_regex_literal(website_hostname)}(:[0-9]+)?"
        f"{_regex_literal(portal_path)}/VirtualHostRoot/{_regex_literal(path)}"
    )
    if path:
        url += "([/?]|$)"
    return f"obj.http.x-url ~ {url}"


def _regex_literal(text):
    # The regex metacharacters a Zope id or a hostname may hold, matched in a
    # bracket expression and not with a backslash: the operator sends the ban
    # as a Varnish CLI line, where "\." is an invalid escape
    return "".join(f"[{char}]" if char in ".$()" else char for char in text)


def _send_vinyl_bans(committed, caching_servers, expression):
    if not committed:
        return
    for caching_server in caching_servers:
        if not caching_server:
            continue
        # The proxy picks the cache from the Host header: no site Host here
        ban_url = f"http://{caching_server}/ban"
        logger.info(f"## BAN ## ban_url : {ban_url} ## expression : {expression}")
        try:
            response = requests.post(
                ban_url, json={"expression": expression}, timeout=BAN_TIMEOUT
            )
        except requests.exceptions.RequestException:
            logger.exception(f"## BAN ## failed for ban_url : {ban_url}")
            continue
        # 207: some cache pods missed the ban, 503: all of them
        if response.status_code != 200:
            logger.error(
                f"## BAN ## {ban_url} answered {response.status_code} : "
                f"{response.text}"
            )


def _send_bans(committed, caching_servers, website_hostname, headers, path):
    if not committed:
        return
    for caching_server in caching_servers:
        if not caching_server:
            continue
        if path:
            ban_url = f"http://{caching_server}/{path}"
        else:
            ban_url = f"http://{caching_server}"
        logger.info(
            f"## BAN ## website_hostname : {website_hostname} ## ban_url : {ban_url}"
        )
        try:
            requests.request("BAN", ban_url, headers=headers, timeout=BAN_TIMEOUT)
        except requests.exceptions.RequestException:
            logger.exception(f"## BAN ## failed for ban_url : {ban_url}")


@implementer(IETagValue)
@adapter(Interface, Interface)
class LastBan:
    """The ``lastBan`` etag component, returning the time of the site's last
    BAN
    """

    def __init__(self, published, request):
        self.published = published
        self.request = request

    def __call__(self):
        registry = queryUtility(IRegistry)
        last_ban = getattr(registry, _LAST_BAN, None)
        if last_ban is None:
            return
        return str(last_ban)
