import smtplib
import logging
from typing import Optional
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from app.core.config import settings
from app.services.currency import format_currency_amount


logger = logging.getLogger("pricehound.email")



class TransactionalEmailService:
    """
    Real Transactional Email Service for Price Drop Alerts.
    Enforces honest fallback behavior: dispatches real SMTP when configured;
    logs an explicit warning and returns False when unconfigured.
    """

    def send_price_alert_email(
        self,
        to_email: str,
        user_name: Optional[str],
        product_title: str,
        old_price: float,
        new_price: float,
        target_price: float,
        product_url: str,
        currency: str = "USD"
    ) -> bool:
        new_price_str = format_currency_amount(new_price, currency)
        old_price_str = format_currency_amount(old_price, currency)
        target_price_str = format_currency_amount(target_price, currency)

        subject = f"Price Alert: '{product_title}' dropped to {new_price_str}!"

        body_html = f"""
        <!DOCTYPE html>
        <html>
          <body style="font-family: Arial, sans-serif; background-color: #090d16; color: #f3f4f6; padding: 20px; margin: 0;">
            <div style="max-width: 600px; margin: 0 auto; background-color: #111827; border-radius: 16px; padding: 24px; border: 1px solid rgba(255,255,255,0.1);">
              <h2 style="color: #10b981; margin-top: 0;">🐕 PriceHound Alert</h2>
              <p>Hi {user_name or 'there'},</p>
              <p>Great news! A product on your watchlist has dropped below your target price of <strong>{target_price_str}</strong>.</p>
              
              <div style="background-color: #1f2937; border-radius: 12px; padding: 16px; margin: 20px 0; border: 1px solid rgba(255,255,255,0.05);">
                <h3 style="margin-top: 0; color: #ffffff;">{product_title}</h3>
                <p style="margin: 4px 0; color: #9ca3af;">Previous Price: <span style="text-decoration: line-through;">{old_price_str}</span></p>
                <p style="margin: 4px 0; font-size: 22px; font-weight: bold; color: #10b981;">New Price: {new_price_str}</p>
              </div>
              
              <div style="text-align: center; margin: 24px 0;">
                <a href="{product_url}" style="background-color: #10b981; color: #090d16; padding: 12px 24px; text-decoration: none; border-radius: 8px; font-weight: bold; display: inline-block;">
                  View Live Deal on Retailer
                </a>
              </div>
              <p style="font-size: 12px; color: #6b7280; text-align: center; margin-top: 24px;">
                PriceHound Gen 5 — Automated Price Intelligence
              </p>
            </div>
          </body>
        </html>
        """

        if not (settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD):
            logger.warning(
                "\n"
                "═══════════════════════════════════════════════════════════════════════\n"
                "[TRANSACTIONAL EMAIL UNCONFIGURED — NO REAL DELIVERY PERFORMED]\n"
                f"  Recipient: {to_email}\n"
                f"  Subject:   {subject}\n"
                f"  Product:   {product_title}\n"
                f"  Price:     {old_price_str} -> {new_price_str} (Target: {target_price_str})\n"
                f"  URL:       {product_url}\n"
                "═══════════════════════════════════════════════════════════════════════"
            )
            return False

        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = settings.EMAIL_FROM
            msg["To"] = to_email
            msg.attach(MIMEText(body_html, "html"))

            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
                server.starttls()
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.sendmail(settings.EMAIL_FROM, [to_email], msg.as_string())

            logger.info(f"Price alert email successfully dispatched to {to_email}")
            return True
        except Exception as e:
            logger.error(f"Failed to dispatch email to {to_email}: {e}")
            return False

    def send_restock_alert_email(
        self,
        to_email: str,
        user_name: Optional[str],
        product_title: str,
        store_name: str,
        price: float,
        product_url: str,
        currency: str = "USD"
    ) -> bool:
        price_str = format_currency_amount(price, currency)
        subject = f"Restock Alert: '{product_title}' is BACK IN STOCK at {store_name}!"

        body_html = f"""
        <!DOCTYPE html>
        <html>
          <body style="font-family: Arial, sans-serif; background-color: #090d16; color: #f3f4f6; padding: 20px; margin: 0;">
            <div style="max-width: 600px; margin: 0 auto; background-color: #111827; border-radius: 16px; padding: 24px; border: 1px solid rgba(255,255,255,0.1);">
              <h2 style="color: #3b82f6; margin-top: 0;">📦 PriceHound Restock Alert</h2>
              <p>Hi {user_name or 'there'},</p>
              <p>An item you were tracking that was previously out of stock is <strong>back in stock</strong> at <strong>{store_name}</strong>!</p>
              
              <div style="background-color: #1f2937; border-radius: 12px; padding: 16px; margin: 20px 0; border: 1px solid rgba(255,255,255,0.05);">
                <h3 style="margin-top: 0; color: #ffffff;">{product_title}</h3>
                <p style="margin: 4px 0; color: #9ca3af;">Retailer: <strong>{store_name}</strong></p>
                <p style="margin: 4px 0; font-size: 22px; font-weight: bold; color: #10b981;">Available Price: {price_str}</p>
              </div>
              
              <div style="text-align: center; margin: 24px 0;">
                <a href="{product_url}" style="background-color: #3b82f6; color: #ffffff; padding: 12px 24px; text-decoration: none; border-radius: 8px; font-weight: bold; display: inline-block;">
                  Buy Now Before It Sells Out
                </a>
              </div>
              <p style="font-size: 12px; color: #6b7280; text-align: center; margin-top: 24px;">
                PriceHound Gen 5 — Automated Inventory & Price Intelligence
              </p>
            </div>
          </body>
        </html>
        """

        if not (settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD):
            logger.warning(
                "\n"
                "═══════════════════════════════════════════════════════════════════════\n"
                "[RESTOCK EMAIL UNCONFIGURED — NO REAL DELIVERY PERFORMED]\n"
                f"  Recipient: {to_email}\n"
                f"  Subject:   {subject}\n"
                f"  Product:   {product_title}\n"
                f"  Store:     {store_name} ({price_str})\n"
                f"  URL:       {product_url}\n"
                "═══════════════════════════════════════════════════════════════════════"
            )
            return False

        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = settings.EMAIL_FROM
            msg["To"] = to_email
            msg.attach(MIMEText(body_html, "html"))

            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
                server.starttls()
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.sendmail(settings.EMAIL_FROM, [to_email], msg.as_string())

            logger.info(f"Restock alert email successfully dispatched to {to_email}")
            return True
        except Exception as e:
            logger.error(f"Failed to dispatch restock email to {to_email}: {e}")
            return False


email_service = TransactionalEmailService()

