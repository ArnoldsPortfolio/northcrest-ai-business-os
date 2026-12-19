from northcrest_invoicing.pay_page import invoice_pay_html


def test_offline_pay_page_shows_company_and_amount() -> None:
    html, status = invoice_pay_html("North Crest Heating", {"title": "Furnace", "number": "1042", "balance_amount": 250}, "Online payment is not turned on.")
    assert status == 200
    assert "North Crest Heating" in html
    assert "1042" in html
    assert "$250.00" in html
    assert "Online payment is not turned on." in html
