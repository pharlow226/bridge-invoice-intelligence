from html.parser import HTMLParser
from pathlib import Path


class Controls(HTMLParser):
    def __init__(self, markup):
        super().__init__()
        self.by_id = {}
        self.feed(markup)

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if "id" in attributes:
            self.by_id[attributes["id"]] = tag, attributes


def test_workspace_navigation_and_technical_disclosures_start_safely():
    markup = (Path(__file__).resolve().parents[1] / "app/portal.html").read_text(encoding="utf-8")
    controls = Controls(markup).by_id
    toggle = controls["navToggle"][1]
    assert toggle["aria-controls"] == "workspaceNav"
    assert "hidden" in toggle
    assert controls["workspaceNav"][0] == "nav"
    for control in ("opsNav", "usageNav"):
        assert "hidden" in controls[control][1]
    assert "inspect" not in controls
    assert "reviewerUploadAction" not in controls
    assert controls["ingestionNav"][0] == "a"
    assert controls["uploadPanel"][0] == "section"
    assert "hidden" in controls["monitor"][1]
    assert controls["monitor"][1]["aria-controls"] == "inspector"
    assert controls["traceConnection"][1]["role"] == "status"
    assert "traceView" not in controls
    assert "traceSelection" not in controls
    assert "previousActive" not in controls
    assert "moreActive" not in controls
    assert controls["traceBusiness"][0] == "ol"
    assert "No operation is running" in markup
    assert "executionChoices(" not in markup
    assert controls["detailInspector"][1]["aria-controls"] == "inspector"
    assert "hidden" in controls["systemNav"][1]
    assert "hidden" in controls["reviewerNav"][1]
    assert "hidden" in controls["reviewerPanel"][1]
    assert "hidden" in controls["reviewerAccountLabel"][1]
    assert controls["selectedFiles"][1]["aria-label"] == "Selected documents"
    assert "hidden" in controls["executionLogs"][1]
    assert controls["channelTabs"][1]["role"] == "tablist"
    assert "hidden" in controls["reviewerBudget"][1]
    assert "hidden" in controls["reviewerDeferral"][1]
    assert controls["reviewerDeferral"][1]["role"] == "status"
    assert controls["expenditureProtection"][1]["aria-labelledby"] == "expenditureProtectionHeading"
    assert controls["invoiceSort"][0] == "select"
    assert controls["sortProcessedAt"][0] == "button"
    for disclosure in ("invoiceTechnical", "traceTechnical"):
        tag, attributes = controls[disclosure]
        assert tag == "details"
        assert "open" not in attributes
