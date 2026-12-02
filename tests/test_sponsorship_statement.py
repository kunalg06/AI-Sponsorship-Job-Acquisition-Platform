"""Posting wording about sponsorship: sentences from stored adverts, invented variants, and the ones a
review found wrong."""

from __future__ import annotations

import pytest

from jobs.sponsorship_statement import REFUSED, RIGHT_TO_WORK, sponsorship_statement


def _level(text):
    found = sponsorship_statement(text)
    return found["level"] if found else None


@pytest.mark.parametrize(
    "text",
    [
        "Although we're unable to provide visa sponsorship at this time, we welcome applications.",
        "Unfortunately, at this time, we are not able to sponsor Skilled Worker visa applications in order to relocate to the UK.",
        "Applicants must be authorized to work in the UK, as Deductive AI is not sponsoring UK visas at this time",
        "* No work visa can be provided for this internship.",
        "No visa sponsorship.",
        "Sponsorship is not available for this position.",
        "Sponsorship for this role cannot be offered.",
        "Visa sponsorship: No",
        "Notes: DOES NOT SPONSOR THIS ROLE",
        "We do not currently offer visa sponsorship.",
        "We can't sponsor visas.",
        "We won't be able to sponsor.",
        "Unfortunately we are not currently able to consider candidates who have visa requirements or who require sponsorship.",
        "You must be able to work in the UK without the need for sponsorship.",
        "Candidates must not require visa sponsorship.",
        "We are not currently able to sponsor visas for fellows.",
    ],
)
def test_refusals(text):
    found = sponsorship_statement("About the role.\n" + text + "\nBenefits follow.")
    assert found and found["level"] == REFUSED
    assert len(found["sentences"]) == 1
    assert found["sentences"][0] in text
    assert found["sentences"][0].rstrip(".")[-20:] in text


@pytest.mark.parametrize(
    "text",
    [
        "To be considered for this role, you must already reside in the United Kingdom and hold full, unrestricted Right to Work in the UK.",
        "* Eligible to work in the United Kingdom.",
        "- The right to work in the UK",
        "- Knowledge of Python - A creative problem-solver - The right to work in the UK",
        "Right to work in the UK is required.",
        "You have the right to work in the UK.",
        "Applicants must be legally authorized to work in the United Kingdom.",
    ],
)
def test_requirement_without_any_offer(text):
    assert _level(text) == RIGHT_TO_WORK


@pytest.mark.parametrize(
    "text",
    [
        "*Right to Work:* Applicants must have the right to work in the UK or meet the applicable sponsorship requirements.",
        "* You have the right to work in the UK or a visa with at least 6 months remaining (we can sponsor a Skilled Worker visa post-probation)",
        "- Right to work in the UK or eligibility for Skilled Worker sponsorship.",
        "You must have the right to work in the UK. We are able to offer visa sponsorship for this position.",
        "You must have the right to work in the UK.\n* UK visa sponsorship",
        "We are able to offer visa sponsorship for this position.",
        "Visa sponsorship: Yes",
        "Visa sponsorship: We do sponsor visas!",
        "However, we aren't able to successfully sponsor visas for every role and every candidate.",
        "We cannot sponsor visas for all roles.",
        "Full visa sponsorship is available for qualified international candidates.",
        "We are the proud sponsor of the London Marathon.",
        "Contribute to high-impact conference, journal and sponsor-facing scientific outputs.",
        "Check Sponsorship Now",
        "If you do not need us to worry about sponsorship, tell us.",
        "No sponsorship experience needed for this events role.",
        "All offers are subject to right to work checks.",
        "You must complete right to work checks before starting.",
        "Do you have the right to work in the UK?",
        "Sponsor Status: Verified sponsor (established)",
    ],
)
def test_no_warning(text):
    assert sponsorship_statement(text) is None


def test_a_refusal_is_reported_even_beside_an_offer_and_quotes_only_the_refusal():
    found = sponsorship_statement("Visa sponsorship: We do sponsor visas! We are not currently able to sponsor visas for fellows.")
    assert found == {"level": REFUSED, "sentences": ["We are not currently able to sponsor visas for fellows."]}


@pytest.mark.parametrize(
    "text",
    [
        "WE’RE UNABLE TO PROVIDE VISA SPONSORSHIP",
        "**We are unable to provide** visa sponsorship",
        "We are unable to provide visa sponsorship\\.",
        "• Great team\n•  We are unable to provide visa sponsorship",
    ],
)
def test_typography_does_not_change_the_result(text):
    assert _level(text) == REFUSED


@pytest.mark.parametrize("text", [None, "", "   \n  "])
def test_empty_text(text):
    assert sponsorship_statement(text) is None


def test_quotes_are_bounded_in_length_and_number_and_not_repeated():
    long = "Intro " + "word " * 200 + "we are unable to sponsor visas " + "tail " * 200
    quote = sponsorship_statement(long)["sentences"][0]
    assert "unable to sponsor" in quote and len(quote) <= 402
    many = "\n".join(["No visa sponsorship."] * 3 + [f"We cannot sponsor visas in team {n}." for n in range(5)])
    sentences = sponsorship_statement(many)["sentences"]
    assert len(sentences) == 3 and len(set(sentences)) == 3


# ---- sentences the adversarial review reproduced as wrong


@pytest.mark.parametrize(
    "text",
    [
        "Must have right to work in the U.K. without sponsorship.",
        "We are unable to provide visa\nsponsorship for this role.",
        "We are\nunable to provide visa sponsorship.",
        "We cannot offer Certificates of Sponsorship.",
        "No Certificate of Sponsorship will be issued.",
        "This role is not eligible for sponsorship.",
        "This role does not qualify for visa sponsorship.",
        "We never sponsor visas.",
        "No Tier 2 sponsorship.",
        "We do not offer relocation or visa sponsorship.",
        "We are unable to offer visa or work permit sponsorship.",
        "We are unable to offer Tier 2 sponsorship.",
        "We are unable, at this time, to offer sponsorship.",
        "We are not willing to sponsor visas.",
        "Visa sponsorship is not currently being offered.",
        "This position doesn't come with sponsorship.",
        "Sponsorship: Not provided",
        "Visa Sponsorship\nNo",
        "| Visa sponsorship | No |",
        "Visa sponsorship available: No",
        "Visa sponsorship? No",
        "We donʼt sponsor.",
        "You must be able to work in the UK without Skilled Worker sponsorship.",
        "Candidates must not currently require sponsorship.",
        "If you require sponsorship, unfortunately we cannot offer it.",
        "We cannot sponsor visas, and this applies to all candidates.",
        "Every role is different, but we cannot sponsor visas.",
        "We cannot sponsor visas for every role, but for this one no visa sponsorship is offered.",
    ],
)
def test_reviewed_refusals(text):
    assert _level(text) == REFUSED


@pytest.mark.parametrize(
    "text",
    [
        "Eligible to work in the UK with or without sponsorship.",
        "We do not discriminate and will consider applicants who require sponsorship.",
        "We won't hesitate to hire people who need sponsorship.",
        "Not all employers consider applicants who require sponsorship, but we do.",
        "No sponsorship required.",
        "No sponsorship fees are charged to candidates.",
        "There is no sponsorship deadline.",
        "We have no sponsorship restrictions.",
        "No sponsorship of political events.",
        "Our sponsorship team is not available at weekends.",
        "You will not be sponsoring events in this role.",
        "We are not a sponsor of this event.",
        "Visa sponsorship: No problem, we offer it.",
        "Whether or not sponsorship is available depends on the role.",
        "If sponsorship is not offered by your university, apply anyway.",
        "If you are not able to work without sponsorship, we can help.",
        "Are you able to work in the UK without sponsorship?",
        "Is visa sponsorship not available?",
        "We cannot sponsor visas for every single role.",
        "We are unable to sponsor visas for all of our roles.",
        "We cannot sponsor visas for some roles.",
        "You do not need to have the right to work in the UK to apply.",
        "You don't need to already have the right to work in the UK.",
        "We will help you if you need to obtain the right to work in the UK.",
        "We'll need to see proof of your right to work in the UK before you start.",
        "We must ensure all hires have the right to work in the UK.",
        "We need to verify your right to work in the UK.",
    ],
)
def test_reviewed_false_alarms(text):
    assert sponsorship_statement(text) is None


@pytest.mark.parametrize(
    "offer",
    [
        "We sponsor visas.",
        "We can provide a Certificate of Sponsorship.",
        "We offer relocation and visa sponsorship.",
        "Benefits: visa sponsorship",
        "We cannot sponsor visas for every role.",
    ],
)
def test_a_recognised_offer_or_caveat_silences_a_bare_requirement(offer):
    assert sponsorship_statement("You must have the right to work in the UK.\n" + offer) is None


@pytest.mark.parametrize(
    "other",
    [
        "Study sponsorship is available.",
        "We offer sponsorship for professional certifications.",
        "We are happy to sponsor your professional qualifications.",
        "We do sponsorship of local charities.",
        "We offer a sponsored gym membership.",
        "It is unlikely sponsorship will be offered.",
    ],
)
def test_unrelated_or_doubtful_sponsorship_is_not_an_offer(other):
    assert _level("You must have the right to work in the UK.\n" + other) == RIGHT_TO_WORK


@pytest.mark.parametrize(
    "text",
    [
        "You must have the right to work in the UK and pass right to work checks.",
        "You must have the right to work in the UK as we do not hold a sponsor licence.",
    ],
)
def test_a_real_requirement_is_not_hidden_by_the_rest_of_its_sentence(text):
    assert _level(text) in (RIGHT_TO_WORK, REFUSED)


@pytest.mark.parametrize(
    "text",
    ["We cannot sponsor visas, e.g. Skilled Worker.", "Must have right to work in the U.K. without sponsorship."],
)
def test_abbreviations_do_not_cut_the_quote(text):
    assert sponsorship_statement(text)["sentences"] == [text]
