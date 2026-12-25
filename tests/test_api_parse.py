"""Pure-logic tests for liangxin.api parsing helpers (no HA required)."""

import json

from liangxin.api import (
    parse_device,
    parse_device_list,
    parse_dps,
    parse_homes,
    parse_schema,
    scale_value,
    unscale_value,
)

SCHEMA_LIST = [
    {
        "id": 1,
        "code": "switch",
        "type": "bool",
        "mode": "rw",
        "property": "{}",
    },
    {
        "id": 2,
        "code": "temp_set",
        "type": "value",
        "mode": "rw",
        "property": json.dumps(
            {"scale": 1, "min": 50, "max": 350, "step": 5, "unit": "℃"}
        ),
    },
    {
        "id": 3,
        "code": "temp_current",
        "type": "value",
        "mode": "ro",
        "property": {"scale": 1, "min": -200, "max": 600, "step": 1},
    },
    {
        "id": 4,
        "code": "mode",
        "type": "enum",
        "mode": "rw",
        "property": {"range": ["heat", "cool", "auto"]},
    },
]


def test_parse_schema_list_with_property_json_string():
    schema = parse_schema(SCHEMA_LIST)
    assert set(schema) == {"switch", "temp_set", "temp_current", "mode"}
    temp_set = schema["temp_set"]
    assert temp_set.dp_id == "2"
    assert temp_set.type == "value"
    assert temp_set.scale == 1
    assert temp_set.min == 50
    assert temp_set.max == 350
    assert temp_set.step == 5
    assert schema["mode"].range == ["heat", "cool", "auto"]


def test_parse_schema_wrapped_and_string_forms():
    wrapped = {"schema": json.dumps(SCHEMA_LIST)}
    assert parse_schema(wrapped)["temp_set"].scale == 1
    assert parse_schema(json.dumps(SCHEMA_LIST))["switch"].type == "bool"
    schema_map = {"schemaMap": {str(e["id"]): e for e in SCHEMA_LIST}}
    assert parse_schema(schema_map)["temp_current"].dp_id == "3"


def test_parse_schema_mapping_by_code():
    schema = parse_schema(
        {"temp_set": {"id": 2, "type": "value", "scale": 1, "min": 50, "max": 350}}
    )
    assert schema["temp_set"].dp_id == "2"
    assert schema["temp_set"].min == 50


def test_parse_dps_shapes():
    assert parse_dps({"1": True, "2": 225}) == {"1": True, "2": 225}
    assert parse_dps(json.dumps({"1": False})) == {"1": False}
    assert parse_dps([{"id": 2, "value": 230}, {"dpId": "3", "value": 215}]) == {
        "2": 230,
        "3": 215,
    }
    assert parse_dps({"dps": {"1": True}}) == {"1": True}


def test_parse_device_and_list_shapes():
    device_raw = {
        "devId": "abc123",
        "name": "客厅地暖",
        "productId": "pid1",
        "online": True,
        "dps": {"1": True, "2": 225, "3": 213, "4": "heat"},
        "schema": SCHEMA_LIST,
    }
    device = parse_device(device_raw)
    assert device is not None
    assert device.name == "客厅地暖"
    assert device.online is True
    assert device.value_for_code("temp_set") == 225
    assert device.schema["mode"].range == ["heat", "cool", "auto"]

    for payload in (
        [device_raw],
        {"devices": [device_raw]},
        {"list": [device_raw]},
        {"result": {"deviceList": [device_raw]}},
        json.dumps([device_raw]),
    ):
        devices = parse_device_list(payload)
        assert [d.dev_id for d in devices] == ["abc123"], payload


def test_parse_device_list_dedupes_and_skips_garbage():
    payload = {"devices": [{"devId": "a"}, {"devId": "a"}, {"nope": 1}, "x"]}
    assert [d.dev_id for d in parse_device_list(payload)] == ["a"]
    assert parse_device({"name": "no id"}) is None
    assert parse_device_list({"unknown": []}) == []


def test_parse_homes_shapes():
    assert parse_homes([{"homeId": 111, "name": "家"}]) == [
        {"home_id": "111", "name": "家"}
    ]
    assert parse_homes({"result": [{"gid": "222", "name": "别墅"}]}) == [
        {"home_id": "222", "name": "别墅"}
    ]
    assert parse_homes({"nope": 1}) == []


def test_scale_roundtrip():
    assert scale_value(225, 1) == 22.5
    assert scale_value(22, 0) == 22.0
    assert scale_value(None, 1) is None
    assert scale_value("bad", 1) is None
    assert unscale_value(22.5, 1) == 225
    assert unscale_value(22.54, 1) == 225
    assert unscale_value(22, 0) == 22
