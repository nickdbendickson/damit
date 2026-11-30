"""National address points (0.6.0): source choice, NAD paging, unit collapse, coverage warning. A fake HTTP
getter stands in for the services; nothing goes online."""
import json
import urllib.parse

from _helpers import ROOT  # noqa: F401
from damit_hazard.engine import address_points as AP
from damit_hazard.engine import receptors as R


def _pt(x, y, **props):
    return {"type": "Feature", "geometry": {"type": "Point", "coordinates": [x, y]}, "properties": props}


class FakeHttp(object):
    """Answers the NAD status layer, the NAD points layer and any other layer from dicts."""

    def __init__(self, status=None, layers=None, fail=()):
        self.status, self.layers, self.fail, self.calls = status, layers or {}, set(fail), []

    def __call__(self, url, timeout):
        self.calls.append(url)
        base, _, qs = url.partition("/query?")
        q = dict(urllib.parse.parse_qsl(qs))
        if base in self.fail:
            raise IOError("unreachable")
        if base == AP.NAD_STATUS_LAYER:
            feats = [] if self.status is None else [{"attributes": self.status}]
            return json.dumps({"features": feats}).encode()
        pts = self.layers.get(base, [])
        off, n = int(q.get("resultOffset", 0)), int(q.get("resultRecordCount", AP.PAGE))
        page = pts[off:off + n]
        return json.dumps({"type": "FeatureCollection", "features": page,
                           "properties": {"exceededTransferLimit": off + n < len(pts)}}).encode()


BBOX = (-97.3, 46.8, -97.1, 47.0)
TABLE = {"states": {"NE": {"state_layer": {"name": "Nebraska Address Points", "agency": "NE PSC",
                                           "arcgis": "https://ne.example/FeatureServer/0"},
                           "prefer_over_nad": False}}}


def test_sources_table_covers_every_state_with_nad_counts():
    t = AP.load_sources()
    st = t["states"]
    for ab in ("ND", "TX", "CA", "MI", "PA", "NE", "DC"):
        assert ab in st, ab
    assert st["ND"]["nad_coverage"] == "full"
    assert st["MI"]["nad_coverage"] == "none"
    assert st["CA"]["nad_coverage"] in ("thin", "none")
    assert t["nad_layer"] == AP.NAD_LAYER and t["nad_status_layer"] == AP.NAD_STATUS_LAYER
    # only state layers with an ArcGIS URL are ever queried
    queried = [ab for ab, r in st.items() if (r.get("state_layer") or {}).get("arcgis")]
    assert queried == ["NE"]


def test_plan_nad_when_county_in_nad_state_layer_when_not_user_first():
    in_nad = {"state": "NE", "in_nad": True}
    out = {"state": "NE", "in_nad": False}
    assert [u for _l, u, _k in AP.plan("NE", in_nad, TABLE, {})] == [AP.NAD_LAYER]
    assert [u for _l, u, _k in AP.plan("NE", out, TABLE, {})] == ["https://ne.example/FeatureServer/0", AP.NAD_LAYER]
    p = AP.plan("NE", in_nad, TABLE, {"NE": "/data/ne_points.gpkg"})
    assert p[0][1:] == ("/data/ne_points.gpkg", "file") and p[-1][1] == AP.NAD_LAYER
    assert AP.plan(None, None, TABLE, {})[-1][1] == AP.NAD_LAYER


def test_parse_user_sources_tolerates_junk():
    assert AP.parse_user_sources("") == {}
    assert AP.parse_user_sources("not json") == {}
    assert AP.parse_user_sources("[1]") == {}
    assert AP.parse_user_sources('{"pa": " https://x/FeatureServer/0 ", "ca": ""}') == {
        "PA": "https://x/FeatureServer/0"}


def test_nad_pages_and_collapses_units_and_reads_addr_type():
    pts = [_pt(-97.2 + i * 2e-5, 46.9, Add_Number=i, Addr_Type="Unknown", Placement="Unknown") for i in range(4500)]
    # three apartment units on one spot, one commercial, one structure-rooftop residential
    pts += [_pt(-97.15, 46.95, Unit=u, Addr_Type="Residential", Placement="Structure - Rooftop") for u in "ABC"]
    pts += [_pt(-97.14, 46.95, Addr_Type="Commercial", Placement="Parcel - Other")]
    http = FakeHttp(status={"STATE_ABBR": "ND", "NAMELSAD": "Cass County", "CountyStatus": 10},
                    layers={AP.NAD_LAYER: pts})
    res = AP.fetch(BBOX, http, table={"states": {}}, user={})
    assert res["source"] == "USDOT National Address Database" and res["status"]["in_nad"]
    feats = res["features"]
    assert len(feats) == 4500 + 1 + 1            # 3 units -> 1 structure
    apt = [f for f in feats if f["properties"].get("address_units") == "3"]
    assert len(apt) == 1 and apt[0]["properties"]["type"] == "home"
    assert apt[0]["properties"]["Placement"] == "Structure"
    com = [f for f in feats if f["properties"].get("type") == "commercial"]
    assert len(com) == 1
    assert sum(1 for u in http.calls if u.startswith(AP.NAD_LAYER)) == 3     # 2000 + 2000 + 508
    assert not res["warnings"]


def test_points_are_official_address_points_for_the_habitable_rule():
    f = AP.normalize([_pt(-97.2, 46.9, Add_Number=5, StNam_Full="MAIN St", Addr_Type="Unknown",
                          Placement="Unknown", NAD_Source="State of Texas")], "NAD")[0]
    r = R.from_attributes("address_point:1", "structure", f["properties"])
    assert r["is_911"] is True and r["type"] is None             # untyped official point = presumed home
    c = AP.normalize([_pt(-97.2, 46.9, Addr_Type="Commercial")], "NAD")[0]
    rc = R.from_attributes("address_point:2", "structure", c["properties"])
    assert rc["is_911"] is True and rc["type"] == "commercial"


def test_not_in_nad_and_empty_warns_missing_data_not_no_homes():
    http = FakeHttp(status={"STATE_ABBR": "MI", "NAMELSAD": "Kent County", "CountyStatus": 40},
                    layers={AP.NAD_LAYER: []})
    res = AP.fetch(BBOX, http, table={"states": {}}, user={})
    assert res["features"] == [] and res["status"]["status_name"] == "Data not in public domain"
    assert any("does NOT mean no homes" in w for w in res["warnings"])


def test_unreachable_state_layer_falls_back_to_nad_and_never_raises():
    pts = [_pt(-97.2, 46.9, Addr_Type="Residential")]
    http = FakeHttp(status={"STATE_ABBR": "NE", "NAMELSAD": "X County", "CountyStatus": 20},
                    layers={AP.NAD_LAYER: pts}, fail={"https://ne.example/FeatureServer/0"})
    res = AP.fetch(BBOX, http, table=TABLE, user={})
    assert res["url"] == AP.NAD_LAYER and len(res["features"]) == 1
    assert any("could not be read" in w for w in res["warnings"])
    # status layer down too: still asks the NAD
    http2 = FakeHttp(layers={AP.NAD_LAYER: pts}, fail={AP.NAD_STATUS_LAYER})
    res2 = AP.fetch(BBOX, http2, table=TABLE, user={})
    assert res2["status"] is None and len(res2["features"]) == 1


def test_empty_state_layer_still_asks_nad():
    pts = [_pt(-97.2, 46.9)]
    http = FakeHttp(status={"STATE_ABBR": "NE", "NAMELSAD": "X County", "CountyStatus": 20},
                    layers={"https://ne.example/FeatureServer/0": [], AP.NAD_LAYER: pts})
    res = AP.fetch(BBOX, http, table=TABLE, user={})
    assert res["url"] == AP.NAD_LAYER and len(res["features"]) == 1


def test_points_outside_the_box_are_dropped():
    feats = AP.normalize([_pt(-97.2, 46.9), _pt(-90.0, 40.0)], "NAD", BBOX)
    assert len(feats) == 1


def test_user_file_is_handed_back_for_qgis_to_open():
    http = FakeHttp(status={"STATE_ABBR": "PA", "NAMELSAD": "Blair County", "CountyStatus": 20})
    res = AP.fetch(BBOX, http, table={"states": {}}, user={"PA": "/data/blair.gpkg"})
    assert res["file"] == "/data/blair.gpkg" and res["features"] is None
