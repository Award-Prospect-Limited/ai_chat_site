"""会话 cookie 安全属性回归测试：SameSite=Lax、HttpOnly、Secure（FORCE_HTTPS 时）都要在。

全部用临时目录里的 SQLite 库，不读真实 .env、不连外网；密钥是测试里随机生成的。
"""
from __future__ import annotations

import os
import secrets
import shutil
import tempfile
import unittest
from unittest import mock


class _CookieTestBase(unittest.TestCase):
    force_https = True

    def setUp(self):
        self._tmpdir = tempfile.mkdtemp(prefix="ai_chat_cookie_test_")
        env = {
            "AI_CHAT_SITE_SECRET_KEY": secrets.token_urlsafe(32),
            "AI_CHAT_SITE_ALLOWED_HOSTS": "chat.test",
            "DATABASE_PATH": os.path.join(self._tmpdir, "test.sqlite3"),
            "UPLOAD_DIR": os.path.join(self._tmpdir, "uploads"),
            "FORCE_HTTPS": "1" if self.force_https else "0",
            "TRUST_PROXY_HEADERS": "1",
        }
        self._env = mock.patch.dict(os.environ, env)
        self._env.start()
        from ai_chat_site import create_app

        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def tearDown(self):
        self._env.stop()
        shutil.rmtree(self._tmpdir, ignore_errors=True)

    def _session_set_cookie(self):
        base = "https://chat.test" if self.force_https else "http://chat.test"
        resp = self.client.get("/auth/login", base_url=base)
        self.assertEqual(resp.status_code, 200)
        name = self.app.config["SESSION_COOKIE_NAME"]
        cookies = [c for c in resp.headers.getlist("Set-Cookie") if c.startswith(f"{name}=")]
        self.assertTrue(cookies, f"登录页应写会话 cookie {name}（CSRF 令牌存在会话里）")
        return [p.strip().lower() for p in cookies[0].split(";")]


class SessionCookieAttributesTest(_CookieTestBase):
    def test_session_cookie_has_samesite_lax_httponly_secure(self):
        parts = self._session_set_cookie()
        self.assertIn("samesite=lax", parts)
        self.assertIn("httponly", parts)
        self.assertIn("secure", parts)

    def test_remember_cookie_config(self):
        cfg = self.app.config
        self.assertTrue(cfg["REMEMBER_COOKIE_HTTPONLY"])
        self.assertEqual(cfg["REMEMBER_COOKIE_SAMESITE"], "Lax")
        self.assertTrue(cfg["REMEMBER_COOKIE_SECURE"])

    def test_session_cookie_name_unchanged(self):
        # 改名会让线上所有人被迫重新登录，这里钉住
        self.assertEqual(self.app.config["SESSION_COOKIE_NAME"], "session")


class LocalHttpCookieTest(_CookieTestBase):
    """本机 http 调试（FORCE_HTTPS=0）：不带 Secure，但 SameSite、HttpOnly 照样在。"""

    force_https = False

    def test_local_http_cookie(self):
        parts = self._session_set_cookie()
        self.assertIn("samesite=lax", parts)
        self.assertIn("httponly", parts)
        self.assertNotIn("secure", parts)
