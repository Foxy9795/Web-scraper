from app.scraper.cascade import is_challenge_page


def test_cloudflare_challenge_detection():
    cf_html = """
    <html>
        <head><title>Just a moment...</title></head>
        <body>
            <h1>Please wait while we verify your browser</h1>
            <div class="cf-turnstile"></div>
            <div id="challenge-running">Checking your connection before proceeding...</div>
        </body>
    </html>
    """
    assert is_challenge_page(cf_html) is True


def test_amazon_robot_check_detection():
    amazon_bot_html = """
    <html>
        <body>
            <h4>Enter the characters you see below</h4>
            <p>Sorry, we just need to make sure you're not a robot.</p>
            <form action="/errors/validateCaptcha">
                <img src="captcha.jpg" />
            </form>
        </body>
    </html>
    """
    assert is_challenge_page(amazon_bot_html) is True


def test_datadome_interstitial_detection():
    datadome_html = """
    <html>
        <head><title>DataDome Protection</title></head>
        <body>
            <div id="datadome-captcha">Please verify you are a human</div>
        </body>
    </html>
    """
    assert is_challenge_page(datadome_html) is True


def test_perimeterx_small_page_detection():
    px_small = """
    <html>
        <head><title>Access Denied</title></head>
        <body>
            <p>Access Denied. You don't have permission to access on this server.</p>
            <script src="https://client.perimeterx.net/px-captcha.js"></script>
        </body>
    </html>
    """
    assert is_challenge_page(px_small) is True


def test_large_legitimate_pdp_not_flagged_by_strict_signatures():
    # Large valid Next.js HTML page (>10,000 chars) containing the word "blocked" or "perimeter" inside product description
    large_valid_html = """
    <!DOCTYPE html>
    <html>
        <head><title>Sony Noise Cancelling Headphones</title></head>
        <body>
            <h1>Sony WH-1000XM5 Wireless Industry Leading Noise Canceling Headphones</h1>
            <span class="price">$398.00</span>
            <div class="description">
                The headphones block background noise. All surrounding ambient chatter is blocked effectively.
                Featuring an ultra-durable perimeter band design.
            </div>
    """ + ("<!-- Padding hydration state data -->\n" * 500) + """
        </body>
    </html>
    """
    assert len(large_valid_html) > 10000
    # Must NOT be flagged as a challenge block!
    assert is_challenge_page(large_valid_html) is False
