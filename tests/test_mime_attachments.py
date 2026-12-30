"""Regression coverage for body actions on text and attached-message MIME parts."""

import email
from email import encoders
from email.mime.message import MIMEMessage
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import pytest

from disclaimr.milter_helper import MilterHelper
from disclaimrwebadmin import constants, models

MARKER = "SIGNATURE"
PLACEHOLDER = "SIGNATURE_PLACEHOLDER"


def _action(kind):
    return models.Action(
        action=kind,
        action_parameters=PLACEHOLDER,
        disclaimer=models.Disclaimer(
            text=MARKER,
            html=f"<p>{MARKER}</p>",
            text_use_template=False,
            html_use_template=False,
            html_use_text=False,
        ),
    )


@pytest.mark.parametrize(
    "kind", [constants.ACTION_ACTION_ADD, constants.ACTION_ACTION_REPLACETAG]
)
@pytest.mark.parametrize("subtype", ["plain", "html"])
@pytest.mark.parametrize("encoding", ["7bit", "base64", "quoted-printable"])
@pytest.mark.parametrize(
    ("disposition", "filename"),
    [("attachment", None), ("attachment", "sample"), ("inline", "sample"), (None, "sample")],
)
def test_text_attachments_are_unchanged(kind, subtype, encoding, disposition, filename):
    message = MIMEMultipart("mixed")
    body = MIMEMultipart("alternative")
    body.attach(MIMEText(f"Body {PLACEHOLDER}", "plain", "us-ascii"))
    body.attach(MIMEText(f"<p>Body {PLACEHOLDER}</p>", "html", "us-ascii"))
    message.attach(body)

    attachment = MIMEText(f"File {PLACEHOLDER}", subtype, "us-ascii")
    if encoding != "7bit":
        del attachment["Content-Transfer-Encoding"]
        if encoding == "base64":
            encoders.encode_base64(attachment)
        else:
            encoders.encode_quopri(attachment)

    if disposition:
        if filename:
            attachment.add_header("Content-Disposition", disposition, filename=filename)
        else:
            attachment.add_header("Content-Disposition", disposition)
    else:
        attachment.set_param("name", filename)

    message.attach(attachment)
    original = email.message_from_bytes(message.as_bytes())
    before = original.get_payload()[1]

    result = MilterHelper({}).do_action(original, _action(kind))
    assert result is not None
    rebuilt = email.message_from_bytes(result.as_bytes())
    after = rebuilt.get_payload()[1]

    assert after.get_payload(decode=True) == before.get_payload(decode=True)
    assert list(after.items()) == list(before.items())

    for part in rebuilt.get_payload()[0].get_payload():
        text = part.get_payload(decode=True).decode(part.get_content_charset())
        assert MARKER in text.replace(PLACEHOLDER, "")
        if kind == constants.ACTION_ACTION_REPLACETAG:
            assert PLACEHOLDER not in text


@pytest.mark.parametrize(
    "kind", [constants.ACTION_ACTION_ADD, constants.ACTION_ACTION_REPLACETAG]
)
def test_attached_message_is_not_modified(kind):
    message = MIMEMultipart("mixed")
    message.attach(MIMEText(f"Body {PLACEHOLDER}", "plain", "us-ascii"))
    attached = MIMEText(f"Original message {PLACEHOLDER}", "plain", "us-ascii")
    attached["Subject"] = "Attached email"
    message.attach(MIMEMessage(attached))

    original = email.message_from_bytes(message.as_bytes())
    before = original.get_payload()[1]
    result = MilterHelper({}).do_action(original, _action(kind))
    assert result is not None
    rebuilt = email.message_from_bytes(result.as_bytes())

    assert rebuilt.get_payload()[1].as_bytes() == before.as_bytes()
    text = rebuilt.get_payload()[0].get_payload(decode=True).decode("ascii")
    assert MARKER in text.replace(PLACEHOLDER, "")
    if kind == constants.ACTION_ACTION_REPLACETAG:
        assert PLACEHOLDER not in text
