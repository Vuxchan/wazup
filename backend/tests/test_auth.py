def test_refresh_cookie_lives_seven_days(new_user):
    user = new_user()
    cookie = user.signin.headers["set-cookie"].lower()
    assert f"max-age={7 * 24 * 60 * 60};" in cookie
    assert "httponly" in cookie and "secure" in cookie

    assert user.post("/api/v1/auth/refresh").status_code == 200
