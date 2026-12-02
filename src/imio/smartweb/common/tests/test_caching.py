# -*- coding: utf-8 -*-

from imio.smartweb.common.caching import BAN_TIMEOUT
from imio.smartweb.common.caching import ban_physicalpath
from imio.smartweb.common.caching import vinyl_ban_expression
from imio.smartweb.common.testing import IMIO_SMARTWEB_COMMON_FUNCTIONAL_TESTING
from plone.app.caching.interfaces import IETagValue
from unittest.mock import Mock
from unittest.mock import patch
from zope.component import getMultiAdapter

import os
import re
import requests
import transaction
import unittest


class TestBanPhysicalpath(unittest.TestCase):
    layer = IMIO_SMARTWEB_COMMON_FUNCTIONAL_TESTING

    def _make_portal(self, path=("", "Plone"), absolute_url="http://www.kamoulox.be"):
        portal = Mock()
        portal.getPhysicalPath.return_value = path
        portal.absolute_url.return_value = absolute_url
        return portal

    @patch("imio.smartweb.common.caching.requests.request")
    @patch("imio.smartweb.common.caching.api.portal.get")
    def test_no_ban_when_caching_servers_not_set(self, mock_portal_get, mock_request):
        mock_portal_get.return_value = self._make_portal()
        env = {k: v for k, v in os.environ.items() if k != "CACHING_SERVERS"}
        with patch.dict(os.environ, env, clear=True):
            ban_physicalpath(None, ("", "Plone", "en"))
        transaction.commit()
        mock_request.assert_not_called()

    @patch("imio.smartweb.common.caching.requests.request")
    @patch("imio.smartweb.common.caching.api.portal.get")
    def test_no_ban_when_caching_servers_is_empty_string(
        self, mock_portal_get, mock_request
    ):
        mock_portal_get.return_value = self._make_portal()
        with patch.dict(os.environ, {"CACHING_SERVERS": ""}):
            ban_physicalpath(None, ("", "Plone", "en"))
        transaction.commit()
        mock_request.assert_not_called()

    @patch("imio.smartweb.common.caching.requests.request")
    @patch("imio.smartweb.common.caching.api.portal.get")
    def test_uses_website_hostname_env_var_as_host_header(
        self, mock_portal_get, mock_request
    ):
        mock_portal_get.return_value = self._make_portal(
            absolute_url="http://portal.internal.kamoulox.be"
        )
        with patch.dict(
            os.environ,
            {"CACHING_SERVERS": "192.168.1.10", "WEBSITE_HOSTNAME": "www.kamoulox.be"},
        ):
            ban_physicalpath(None, ("", "Plone", "en"))
        transaction.commit()
        _, kwargs = mock_request.call_args
        self.assertEqual(kwargs["headers"]["Host"], "www.kamoulox.be")

    @patch("imio.smartweb.common.caching.requests.request")
    @patch("imio.smartweb.common.caching.api.portal.get")
    def test_falls_back_to_portal_absolute_url_when_website_hostname_not_set(
        self, mock_portal_get, mock_request
    ):
        mock_portal_get.return_value = self._make_portal(
            absolute_url="http://fallback.kamoulox.be"
        )
        env = {k: v for k, v in os.environ.items() if k != "WEBSITE_HOSTNAME"}
        with patch.dict(
            os.environ, {**env, "CACHING_SERVERS": "192.168.1.10"}, clear=True
        ):
            ban_physicalpath(None, ("", "Plone", "en"))
        transaction.commit()
        _, kwargs = mock_request.call_args
        self.assertEqual(kwargs["headers"]["Host"], "fallback.kamoulox.be")

    @patch("imio.smartweb.common.caching.requests.request")
    @patch("imio.smartweb.common.caching.api.portal.get")
    def test_website_hostname_takes_precedence_over_portal_url(
        self, mock_portal_get, mock_request
    ):
        mock_portal_get.return_value = self._make_portal(
            absolute_url="http://portal.internal.kamoulox.be"
        )
        with patch.dict(
            os.environ,
            {
                "CACHING_SERVERS": "192.168.1.10",
                "WEBSITE_HOSTNAME": "override.kamoulox.be",
            },
        ):
            ban_physicalpath(None, ("", "Plone", "en"))
        transaction.commit()
        _, kwargs = mock_request.call_args
        self.assertEqual(kwargs["headers"]["Host"], "override.kamoulox.be")

    @patch("imio.smartweb.common.caching.requests.request")
    @patch("imio.smartweb.common.caching.api.portal.get")
    def test_ban_method_is_used(self, mock_portal_get, mock_request):
        mock_portal_get.return_value = self._make_portal()
        with patch.dict(os.environ, {"CACHING_SERVERS": "192.168.1.10"}):
            ban_physicalpath(None, ("", "Plone", "en"))
        transaction.commit()
        args, _ = mock_request.call_args
        self.assertEqual(args[0], "BAN")

    @patch("imio.smartweb.common.caching.requests.request")
    @patch("imio.smartweb.common.caching.api.portal.get")
    def test_ban_url_includes_path_relative_to_portal(
        self, mock_portal_get, mock_request
    ):
        mock_portal_get.return_value = self._make_portal(path=("", "Plone"))
        with patch.dict(os.environ, {"CACHING_SERVERS": "192.168.1.10"}):
            ban_physicalpath(
                None,
                ("", "Plone", "en", "home", "footer"),
            )
        transaction.commit()
        args, _ = mock_request.call_args
        self.assertEqual(args[1], "http://192.168.1.10/en/home/footer")

    @patch("imio.smartweb.common.caching.requests.request")
    @patch("imio.smartweb.common.caching.api.portal.get")
    def test_ban_url_is_server_root_when_banning_portal(
        self, mock_portal_get, mock_request
    ):
        mock_portal_get.return_value = self._make_portal(path=("", "Plone"))
        with patch.dict(os.environ, {"CACHING_SERVERS": "192.168.1.10"}):
            ban_physicalpath(None, ("", "Plone"))
        transaction.commit()
        args, _ = mock_request.call_args
        self.assertEqual(args[1], "http://192.168.1.10")

    @patch("imio.smartweb.common.caching.requests.request")
    @patch("imio.smartweb.common.caching.api.portal.get")
    def test_ban_sent_to_each_caching_server(self, mock_portal_get, mock_request):
        mock_portal_get.return_value = self._make_portal()
        with patch.dict(os.environ, {"CACHING_SERVERS": "10.0.0.1 10.0.0.2"}):
            ban_physicalpath(None, ("", "Plone", "en"))
        transaction.commit()
        self.assertEqual(mock_request.call_count, 2)
        urls = [c[0][1] for c in mock_request.call_args_list]
        self.assertIn("http://10.0.0.1/en", urls)
        self.assertIn("http://10.0.0.2/en", urls)

    @patch("imio.smartweb.common.caching.requests.request")
    @patch("imio.smartweb.common.caching.api.portal.get")
    def test_all_servers_receive_same_host_header(self, mock_portal_get, mock_request):
        mock_portal_get.return_value = self._make_portal()
        with patch.dict(
            os.environ,
            {
                "CACHING_SERVERS": "10.0.0.1 10.0.0.2",
                "WEBSITE_HOSTNAME": "www.kamoulox.be",
            },
        ):
            ban_physicalpath(None, ("", "Plone", "en"))
        transaction.commit()
        for c in mock_request.call_args_list:
            self.assertEqual(c[1]["headers"]["Host"], "www.kamoulox.be")

    @patch("imio.smartweb.common.caching.requests.request")
    @patch("imio.smartweb.common.caching.api.portal.get")
    def test_ban_sent_only_after_commit(self, mock_portal_get, mock_request):
        mock_portal_get.return_value = self._make_portal()
        with patch.dict(os.environ, {"CACHING_SERVERS": "192.168.1.10"}):
            ban_physicalpath(None, ("", "Plone", "en"))
        mock_request.assert_not_called()
        transaction.commit()
        mock_request.assert_called_once()

    @patch("imio.smartweb.common.caching.requests.request")
    @patch("imio.smartweb.common.caching.api.portal.get")
    def test_no_ban_when_transaction_aborted(self, mock_portal_get, mock_request):
        mock_portal_get.return_value = self._make_portal()
        with patch.dict(os.environ, {"CACHING_SERVERS": "192.168.1.10"}):
            ban_physicalpath(None, ("", "Plone", "en"))
        transaction.abort()
        transaction.commit()
        mock_request.assert_not_called()

    @patch("imio.smartweb.common.caching.requests.request")
    @patch("imio.smartweb.common.caching.api.portal.get")
    def test_ban_request_has_timeout(self, mock_portal_get, mock_request):
        mock_portal_get.return_value = self._make_portal()
        with patch.dict(os.environ, {"CACHING_SERVERS": "192.168.1.10"}):
            ban_physicalpath(None, ("", "Plone", "en"))
        transaction.commit()
        _, kwargs = mock_request.call_args
        self.assertEqual(kwargs["timeout"], BAN_TIMEOUT)

    @patch("imio.smartweb.common.caching.requests.request")
    @patch("imio.smartweb.common.caching.api.portal.get")
    def test_failing_server_does_not_stop_other_bans(
        self, mock_portal_get, mock_request
    ):
        mock_portal_get.return_value = self._make_portal()
        mock_request.side_effect = [requests.exceptions.ConnectTimeout(), None]
        with patch.dict(os.environ, {"CACHING_SERVERS": "10.0.0.1 10.0.0.2"}):
            ban_physicalpath(None, ("", "Plone", "en"))
        transaction.commit()
        self.assertEqual(mock_request.call_count, 2)
        self.assertEqual(mock_request.call_args[0][1], "http://10.0.0.2/en")

    @patch("imio.smartweb.common.caching.requests.post")
    @patch("imio.smartweb.common.caching.requests.request")
    @patch("imio.smartweb.common.caching.api.portal.get")
    def test_cloud_vinyl_bans_through_invalidation_proxy(
        self, mock_portal_get, mock_request, mock_post
    ):
        mock_portal_get.return_value = self._make_portal()
        mock_post.return_value = Mock(status_code=200)
        with patch.dict(
            os.environ,
            {
                "CACHING_SERVERS": "cache-invalidation.smartweb:8090",
                "CACHING_SERVERS_TYPE": "cloud-vinyl",
                "WEBSITE_HOSTNAME": "www.kamoulox.be",
            },
        ):
            ban_physicalpath(None, ("", "Plone", "en", "news"))
        mock_post.assert_not_called()
        transaction.commit()
        mock_request.assert_not_called()
        args, kwargs = mock_post.call_args
        self.assertEqual(args[0], "http://cache-invalidation.smartweb:8090/ban")
        self.assertEqual(
            kwargs["json"],
            {
                "expression": vinyl_ban_expression(
                    "www.kamoulox.be", "/Plone", "en/news"
                )
            },
        )
        self.assertNotIn("headers", kwargs)
        self.assertEqual(kwargs["timeout"], BAN_TIMEOUT)

    @patch("imio.smartweb.common.caching.requests.post")
    @patch("imio.smartweb.common.caching.api.portal.get")
    def test_cloud_vinyl_no_ban_when_transaction_aborted(
        self, mock_portal_get, mock_post
    ):
        mock_portal_get.return_value = self._make_portal()
        with patch.dict(
            os.environ,
            {"CACHING_SERVERS": "10.0.0.1", "CACHING_SERVERS_TYPE": "cloud-vinyl"},
        ):
            ban_physicalpath(None, ("", "Plone", "en"))
        transaction.abort()
        transaction.commit()
        mock_post.assert_not_called()

    @patch("imio.smartweb.common.caching.logger")
    @patch("imio.smartweb.common.caching.requests.post")
    @patch("imio.smartweb.common.caching.api.portal.get")
    def test_cloud_vinyl_logs_partial_and_failed_bans(
        self, mock_portal_get, mock_post, mock_logger
    ):
        mock_portal_get.return_value = self._make_portal()
        mock_post.side_effect = [
            requests.exceptions.ConnectTimeout(),
            Mock(status_code=207, text='{"status": "partial"}'),
        ]
        with patch.dict(
            os.environ,
            {
                "CACHING_SERVERS": "10.0.0.1 10.0.0.2",
                "CACHING_SERVERS_TYPE": "cloud-vinyl",
            },
        ):
            ban_physicalpath(None, ("", "Plone", "en"))
        transaction.commit()
        self.assertEqual(mock_post.call_count, 2)
        mock_logger.exception.assert_called_once()
        self.assertIn("207", mock_logger.error.call_args[0][0])

    def _last_ban_etag(self):
        return getMultiAdapter(
            (self.layer["portal"], self.layer["request"]), IETagValue, name="lastBan"
        )()

    def test_last_ban_etag_is_empty_before_any_ban(self):
        self.assertIsNone(self._last_ban_etag())

    @patch("imio.smartweb.common.caching.requests.request")
    @patch("imio.smartweb.common.caching.api.portal.get")
    def test_ban_changes_last_ban_etag(self, mock_portal_get, mock_request):
        mock_portal_get.return_value = self._make_portal()
        ban_physicalpath(None, ("", "Plone", "en"))
        first_ban = self._last_ban_etag()
        self.assertIsNotNone(first_ban)
        ban_physicalpath(None, ("", "Plone", "en"))
        self.assertNotEqual(self._last_ban_etag(), first_ban)


class TestVinylBanExpression(unittest.TestCase):
    """The expression must match the cached URLs, which Traefik's VHM rewrote"""

    def _matches(self, expression, url):
        header, operator, regex = expression.split(" ")
        self.assertEqual((header, operator), ("obj.http.x-url", "~"))
        return re.search(regex, url) is not None

    def _vhm(self, path, host="www.kamoulox.be"):
        return f"/VirtualHostBase/https/{host}:443/Plone/VirtualHostRoot/{path}"

    def test_bans_the_path_and_what_is_under_it(self):
        expression = vinyl_ban_expression("www.kamoulox.be", "/Plone", "en/news")
        self.assertTrue(self._matches(expression, self._vhm("en/news")))
        self.assertTrue(self._matches(expression, self._vhm("en/news/")))
        self.assertTrue(self._matches(expression, self._vhm("en/news/article")))
        self.assertTrue(self._matches(expression, self._vhm("en/news?b_start=20")))

    def test_spares_siblings_and_other_sites(self):
        expression = vinyl_ban_expression("www.kamoulox.be", "/Plone", "en/news")
        self.assertFalse(self._matches(expression, self._vhm("en/newsletter")))
        self.assertFalse(self._matches(expression, self._vhm("en")))
        self.assertFalse(
            self._matches(expression, self._vhm("en/news", host="www.other.be"))
        )
        self.assertFalse(
            self._matches(expression, self._vhm("en/news", host="wwwXkamoulox.be"))
        )

    def test_empty_path_bans_the_whole_site(self):
        expression = vinyl_ban_expression("www.kamoulox.be", "/Plone", "")
        self.assertTrue(self._matches(expression, self._vhm("")))
        self.assertTrue(self._matches(expression, self._vhm("en/news/article")))
        self.assertFalse(self._matches(expression, self._vhm("", host="www.other.be")))

    def test_fits_the_proxy_and_the_varnish_cli(self):
        # One clause with no space (cloud-vinyl's ban allowlist), no backslash
        # (an invalid escape on the Varnish CLI)
        expression = vinyl_ban_expression(
            "www.kamoulox.be", "/Plone", "en/file.pdf/(1)$"
        )
        self.assertEqual(len(expression.split(" ")), 3)
        self.assertNotIn("\\", expression)
        self.assertTrue(self._matches(expression, self._vhm("en/file.pdf/(1)$")))
        self.assertFalse(self._matches(expression, self._vhm("en/fileXpdf/(1)$")))
