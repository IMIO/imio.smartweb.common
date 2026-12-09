# -*- coding: utf-8 -*-

from imio.smartweb.common.caching import BAN_TIMEOUT
from imio.smartweb.common.caching import vinyl_ban_expression
from imio.smartweb.common.testing import IMIO_SMARTWEB_COMMON_ACCEPTANCE_TESTING
from plone.app.testing import SITE_OWNER_NAME
from plone.app.testing import SITE_OWNER_PASSWORD
from plone.app.testing import TEST_USER_NAME
from plone.app.testing import TEST_USER_PASSWORD
from plone.restapi.testing import RelativeSession
from unittest.mock import Mock
from unittest.mock import patch

import os
import unittest

PROXY = "smartweb-cache-invalidation.smartweb:8090"

CLOUD_VINYL_ENV = {
    "CACHING_SERVERS": PROXY,
    "CACHING_SERVERS_TYPE": "cloud-vinyl",
    "WEBSITE_HOSTNAME": "www.kamoulox.be",
}


@patch(
    "imio.smartweb.common.caching.requests.post",
    return_value=Mock(status_code=200),
)
class TestBanSiteCache(unittest.TestCase):
    layer = IMIO_SMARTWEB_COMMON_ACCEPTANCE_TESTING

    def setUp(self):
        self.portal = self.layer["portal"]
        self.api_session = RelativeSession(self.portal.absolute_url())
        self.api_session.headers.update({"Accept": "application/json"})

    def tearDown(self):
        self.api_session.close()

    def _ban_site_cache(self, auth, env=CLOUD_VINYL_ENV):
        self.api_session.auth = auth
        with patch.dict(os.environ, env):
            return self.api_session.post("@ban-site-cache")

    def test_anonymous_cannot_ban(self, mock_post):
        self.assertEqual(self._ban_site_cache(None).status_code, 401)
        mock_post.assert_not_called()

    def test_member_cannot_ban(self, mock_post):
        response = self._ban_site_cache((TEST_USER_NAME, TEST_USER_PASSWORD))
        self.assertEqual(response.status_code, 401)
        mock_post.assert_not_called()

    def test_manager_bans_whole_site(self, mock_post):
        response = self._ban_site_cache((SITE_OWNER_NAME, SITE_OWNER_PASSWORD))
        self.assertEqual(response.status_code, 204)
        portal_path = "/".join(self.portal.getPhysicalPath())
        mock_post.assert_called_once_with(
            f"http://{PROXY}/ban",
            json={
                "expression": vinyl_ban_expression("www.kamoulox.be", portal_path, "")
            },
            timeout=BAN_TIMEOUT,
        )

    def test_no_ban_without_caching_servers(self, mock_post):
        env = dict(CLOUD_VINYL_ENV, CACHING_SERVERS="")
        response = self._ban_site_cache((SITE_OWNER_NAME, SITE_OWNER_PASSWORD), env)
        self.assertEqual(response.status_code, 204)
        mock_post.assert_not_called()
