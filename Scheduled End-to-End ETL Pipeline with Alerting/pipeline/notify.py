"""ALERTS: email notifications sent with Python's built-in smtplib.

Three kinds of email go to ALERT_TO (mthandekidev@gmail.com by default):
  1. Increase alert : Ronaldo's goals and/or assists went up since last run
  2. Failure alert  : the pipeline crashed (includes the error + log path)
  3. Summary report : after every successful run, only if
                      SEND_SUMMARY_EVERY_RUN=true in .env

If email isn't configured, the pipeline logs a warning and keeps going:
a missing password should never stop the data from loading.
"""
import logging
import smtplib
import ssl
from email.message import EmailMessage
from html import escape

import pandas as pd

from pipeline import config

logger = logging.getLogger(__name__)

BLUE, YELLOW, BLACK = "#0b3d91", "#ffd100", "#0a0a0a"


def send_email(subject: str, text: str, html: str | None = None) -> bool:
    """Send one email. Returns True if it was sent."""
    if not config.EMAIL_ENABLED:
        logger.info("Email disabled (EMAIL_ENABLED=false); not sending '%s'", subject)
        return False
    if not (config.SMTP_USER and config.SMTP_PASSWORD):
        logger.warning("SMTP_USER/SMTP_PASSWORD not set in .env; skipped email '%s'", subject)
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = config.SMTP_USER
    msg["To"] = config.ALERT_TO
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")

    try:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=20) as server:
            server.starttls(context=ssl.create_default_context())
            server.login(config.SMTP_USER, config.SMTP_PASSWORD)
            server.send_message(msg)
    except (smtplib.SMTPException, OSError) as exc:
        logger.error("Could not send email '%s': %s", subject, exc)
        return False

    logger.info("Email sent to %s: %s", config.ALERT_TO, subject)
    return True


# --- building blocks ------------------------------------------------------
def _table_html(df: pd.DataFrame) -> str:
    head = "".join(f"<th style='padding:6px 10px;background:{BLUE};color:#fff;"
                   f"text-align:left'>{escape(c.replace('_', ' ').title())}</th>"
                   for c in df.columns)
    body = ""
    for i, row in enumerate(df.itertuples(index=False)):
        bg = "#f4f6fb" if i % 2 else "#ffffff"
        cells = "".join(
            f"<td style='padding:6px 10px'>{'—' if pd.isna(v) else escape(str(v))}</td>"
            for v in row)
        body += f"<tr style='background:{bg}'>{cells}</tr>"
    return (f"<table style='border-collapse:collapse;font-family:Arial,sans-serif;"
            f"font-size:14px'><tr>{head}</tr>{body}</table>")


def _wrap_html(title: str, inner: str) -> str:
    return (f"<div style='font-family:Arial,sans-serif;max-width:640px'>"
            f"<div style='background:{BLACK};color:{YELLOW};padding:14px 18px;"
            f"font-size:20px;font-weight:bold'>{escape(title)}</div>"
            f"<div style='padding:16px 18px;border:3px solid {BLUE};border-top:0'>"
            f"{inner}</div></div>")


# --- the three emails -----------------------------------------------------
def send_increase_alert(change: dict, transformed: dict) -> bool:
    parts = []
    if change["goals_diff"] > 0:
        parts.append(f"+{change['goals_diff']} goal{'s' if change['goals_diff'] != 1 else ''}")
    if change["assists_diff"] > 0:
        parts.append(f"+{change['assists_diff']} assist{'s' if change['assists_diff'] != 1 else ''}")
    headline = " and ".join(parts) or "new numbers"
    subject = f"⚽ Ronaldo update: {headline}"
    seasons = ", ".join(str(s) for s in transformed["totals"]["seasons_covered"])

    lines = [f"  {d['season']} {d['team']} - {d['competition']}: "
             f"goals {d['goals_diff']:+d} (now {d['goals_now']}), "
             f"assists {d['assists_diff']:+d} (now {d['assists_now']})"
             for d in change["details"]]
    text = (f"Cristiano Ronaldo's numbers went up since the last run ({change['since']}).\n\n"
            f"Goals:   {change['goals_before']} -> {change['goals_now']} ({change['goals_diff']:+d})\n"
            f"Assists: {change['assists_before']} -> {change['assists_now']} ({change['assists_diff']:+d})\n"
            f"(totals across seasons {seasons})\n\nWhere:\n" + "\n".join(lines) +
            f"\n\n{transformed['summary'].to_string(index=False)}\n")

    stat = ("<td style='padding:10px 18px;text-align:center'>"
            "<div style='font-size:13px;color:#555'>{label}</div>"
            f"<div style='font-size:30px;font-weight:bold;color:{BLUE}'>{{now}}</div>"
            "<div style='font-size:14px;color:#1a7f37'>{diff:+d} since last run</div></td>")
    where = "".join(
        f"<li><b>{d['season']} {escape(d['team'])}</b> ({escape(d['competition'])}): "
        f"goals {d['goals_diff']:+d}, assists {d['assists_diff']:+d}</li>"
        for d in change["details"])
    inner = (f"<p>Ronaldo's numbers went up since the last run "
             f"({escape(str(change['since']))}).</p><table><tr>"
             + stat.format(label="Goals", now=change["goals_now"], diff=change["goals_diff"])
             + stat.format(label="Assists", now=change["assists_now"], diff=change["assists_diff"])
             + f"</tr></table><p style='color:#555;font-size:13px'>Totals across seasons "
               f"{escape(seasons)}.</p><h3>Where</h3><ul>{where}</ul>"
             + "<h3>Latest table</h3>" + _table_html(transformed["summary"]))
    return send_email(subject, text, _wrap_html(f"Ronaldo update: {headline}", inner))


def send_failure_alert(error: Exception, run_id: int | None, traceback_text: str) -> bool:
    subject = f"❌ Ronaldo ETL failed: {type(error).__name__}"
    text = (f"The pipeline run {run_id} failed.\n\nError: {error}\n\n"
            f"Log file: {config.LOG_FILE}\n\n{traceback_text[-3000:]}")
    inner = (f"<p>Run <b>{run_id}</b> failed with <b>{escape(type(error).__name__)}</b>:</p>"
             f"<p style='background:#fff4f4;padding:10px'>{escape(str(error))}</p>"
             f"<p>Full details are in <code>{escape(str(config.LOG_FILE))}</code>.</p>"
             f"<pre style='font-size:12px;background:#f4f4f4;padding:10px;"
             f"white-space:pre-wrap'>{escape(traceback_text[-3000:])}</pre>")
    return send_email(subject, text, _wrap_html("Ronaldo ETL failed", inner))


def send_summary(transformed: dict, run_id: int, duration_s: float) -> bool:
    t = transformed["totals"]
    subject = f"✅ Ronaldo ETL run {run_id}: {t['goals']} goals, {t['assists']} assists"
    text = (f"Run {run_id} finished in {duration_s:.1f}s.\n\n"
            f"{transformed['summary'].to_string(index=False)}\n")
    inner = (f"<p>Run {run_id} finished in {duration_s:.1f}s. No problems.</p>"
             + _table_html(transformed["summary"]))
    return send_email(subject, text, _wrap_html("Ronaldo ETL summary", inner))
