"""Regression coverage for transfer encoding after inserting Unicode signatures."""

import email
from email import policy
from email.message import EmailMessage

import pytest

from disclaimr.milter_helper import MilterHelper
from disclaimrwebadmin import constants, models
from tests.test_milter_pipeline import _connected_helper, _send, _setup_rule

SIGNATURE = "Grüße aus Berlin"


@pytest.mark.parametrize(
    ("encoding", "expected"),
    [("7bit", "quoted-printable"), ("quoted-printable", "quoted-printable"), ("base64", "base64")],
)
def test_unicode_signature_has_valid_transfer_encoding(encoding, expected):
    original = EmailMessage(policy=policy.SMTP)
    original.set_content("Original body", charset="utf-8", cte=encoding)
    action = models.Action(
        action=constants.ACTION_ACTION_ADD,
        disclaimer=models.Disclaimer(text=SIGNATURE, text_use_template=False),
    )

    result = MilterHelper({}).do_action(email.message_from_bytes(original.as_bytes()), action)
    assert result is not None
    assert result["Content-Transfer-Encoding"] == expected
    rebuilt = email.message_from_bytes(result.as_bytes())
    assert rebuilt["Content-Transfer-Encoding"] == expected
    assert rebuilt.get_payload().isascii()
    assert SIGNATURE in rebuilt.get_payload(decode=True).decode("utf-8")


def test_ascii_signature_keeps_7bit_encoding():
    original = EmailMessage(policy=policy.SMTP)
    original.set_content("Original body", charset="utf-8", cte="7bit")
    action = models.Action(
        action=constants.ACTION_ACTION_ADD,
        disclaimer=models.Disclaimer(text="ASCII signature", text_use_template=False),
    )

    result = MilterHelper({}).do_action(email.message_from_bytes(original.as_bytes()), action)
    assert result is not None
    rebuilt = email.message_from_bytes(result.as_bytes())
    assert rebuilt["Content-Transfer-Encoding"] == "7bit"
    assert b"ASCII signature" in rebuilt.get_payload(decode=True)


def test_unicode_signature_changes_milter_transfer_encoding_header(db):
    _setup_rule(text=SIGNATURE)
    headers = [
        ("From", "alice@example.com"),
        ("Content-Type", "text/plain; charset=utf-8"),
        ("Content-Transfer-Encoding", "7bit"),
    ]
    workflow = _send(_connected_helper(), headers, [b"Original body"])
    assert workflow["change_header"]["Content-Transfer-Encoding"] == "quoted-printable"

    rebuilt = email.message_from_string(
        "Content-Type: text/plain; charset=utf-8\n"
        "Content-Transfer-Encoding: quoted-printable\n\n"
        + workflow["repl_body"]
    )
    assert rebuilt.get_payload().isascii()
    assert SIGNATURE in rebuilt.get_payload(decode=True).decode("utf-8")
