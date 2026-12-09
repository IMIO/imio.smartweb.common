# -*- coding: utf-8 -*-

from imio.smartweb.common.caching import ban_physicalpath
from plone.protect.interfaces import IDisableCSRFProtection
from plone.restapi.services import Service
from zope.interface import alsoProvides


class BanSiteCache(Service):
    """Ban the whole site from the HTTP cache, e.g. after a theme upload"""

    def reply(self):
        # The ban writes the registry (lastBan ETag): an API call has no CSRF
        # token
        alsoProvides(self.request, IDisableCSRFProtection)
        ban_physicalpath(self.request, self.context.getPhysicalPath())
        return self.reply_no_content()
