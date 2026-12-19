def test_routes(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda e: errors.append(e.text) if e.type == "error" else None)
    page.on("response", lambda r: errors.append((r.url, r.status)) if r.status >= 400 else None)
    for route in ["", "estimator", "explorer", "risk", "about"]:
        page.goto("http://localhost:8080/" + route, wait_until="networkidle")
        assert page.locator("#main").inner_text()
    assert not errors
