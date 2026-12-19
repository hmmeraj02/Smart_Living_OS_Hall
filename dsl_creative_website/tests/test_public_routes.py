from odoo import http
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestCreativeInternationalPublicRoutes(HttpCase):
    """Smoke-test the public URLs shipped by the website module."""

    def test_public_routes_are_reachable(self):
        routes = [
            "/",
            "/about",
            "/how-it-works",
            "/accommodation",
            "/accommodation/facilities",
            "/fees-payments",
            "/dining",
            "/maintenance",
            "/utilities",
            "/security",
            "/student-life",
            "/policies",
            "/notices",
            "/support",
            "/complaints",
            "/emergency",
            "/faq",
            "/contact",
            "/privacy",
            "/terms",
            "/accessibility",
            "/web/login",
        ]
        for route in routes:
            with self.subTest(route=route):
                response = self.url_open(route)
                self.assertEqual(response.status_code, 200, route)

    def test_allocation_route_requires_login(self):
        response = self.url_open("/my/hall/allocation/new", allow_redirects=False)
        self.assertIn(response.status_code, (302, 303))
        location = response.headers.get("Location", "")
        self.assertIn("/web/login", location)

    def test_web_login_wrong_credentials_keeps_custom_layout(self):
        response = self.url_open(
            "/web/login",
            data={
                "csrf_token": http.Request.csrf_token(self),
                "login": "nonexistent@user.com",
                "password": "wrongpassword",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("ci-login-panel", response.text)
        self.assertIn("ci-login-grid", response.text)
        self.assertIn("Wrong login/password", response.text)


