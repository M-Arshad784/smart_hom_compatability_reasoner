import os
import csv
import copy
import streamlit as st
import pandas as pd

st.set_page_config(page_title="Smart Home Reasoner", page_icon="🏠", layout="wide")

# ------------------------- KNOWLEDGE BASE --------------------

SUB = {
    "Device": "Thing", "Room": "Thing", "Hub": "Thing",
    "SmartLight": "Device", "Thermostat": "Device", "Camera": "Device",
    "Sensor": "Device", "SmartPlug": "Device", "Appliance": "Device",
    "HeavyAppliance": "Appliance",
    "Kitchen": "Room", "LivingRoom": "Room", "Bathroom": "Room",
    "Laundry": "Room", "Bedroom": "Room", "Garden": "Room"
}

DISJOINT = [
    ("Camera", "SmartLight"),
    ("Camera", "Thermostat"),
    ("SmartLight", "Thermostat")
]
NEEDS_HUB = {"Zigbee", "ZWave", "Bluetooth"}
WET_ROOMS = {"Bathroom", "Laundry"}
PROTOCOLS = ["WiFi", "Zigbee", "ZWave", "Bluetooth"]

RULES = {
    "R1": "Device must have exactly one protocol",
    "R2": "Device must be in a valid room",
    "R3": "Zigbee/ZWave/Bluetooth needs a hub",
    "R4": "Hub must support device protocol",
    "R5": "Bluetooth hub must be in the same room",
    "R6": "Disjoint classes cannot be combined",
    "R7": "Camera is not allowed in the Bathroom",
    "R8": "Outdoor device must be in the Garden",
    "R9": "Non-waterproof device is not allowed in wet rooms",
    "R10": "Heavy appliance needs a suitable SmartPlug",
    "R11": "Plug must be a SmartPlug",
    "R12": "Room power limit must not be exceeded",
    "R13": "House power limit must not be exceeded",
    "R14": "Hub capacity must not be exceeded",
    "R15": "Only one thermostat is allowed per room",
    "R16": "Thermostat needs a sensor in the same room",
    "R17": "Device must have a known class",
    "R18": "Hub must be in a valid room"
}


def is_a(cls, target):
    while cls:
        if cls == target:
            return True
        cls = SUB.get(cls)
    return False


# ------------------------- DATASET ---------------------------

def load_dataset(path="energydata_complete.csv", humid_limit=45):
    """Returns (house power limit, humid rooms). Uses defaults if no CSV."""
    columns = {
        "RH_1": "Kitchen", "RH_2": "LivingRoom", "RH_3": "Laundry",
        "RH_5": "Bathroom", "RH_9": "Bedroom"
    }
    default = (5000, set(WET_ROOMS))

    if not os.path.exists(path):
        return default

    try:
        peak, count = 0.0, 0
        totals = dict.fromkeys(columns, 0.0)

        with open(path, newline="", encoding="utf-8-sig") as file:
            for row in csv.DictReader(file):
                try:
                    appliance = float(row["Appliances"])
                    humidity = {c: float(row[c]) for c in columns}
                except (KeyError, TypeError, ValueError):
                    continue
                peak = max(peak, appliance)
                for c, v in humidity.items():
                    totals[c] += v
                count += 1

        if count == 0:
            return default

        humid = {columns[c] for c in columns if totals[c] / count > humid_limit}
        return peak * 6, humid

    except (OSError, UnicodeDecodeError, csv.Error):
        return default


# ------------------------- HOUSE MODEL -----------------------

def build_house(house_limit, humid):
    return {
        "house_limit": house_limit,
        "humid": set(humid),
        "rooms": {
            room: {"type": room, "limit": power}
            for room, power in [
                ("Kitchen", 3500), ("LivingRoom", 2000),
                ("Bathroom", 2000), ("Laundry", 3500),
                ("Bedroom", 2000), ("Garden", 1500)
            ]
        },
        "hubs": {
            "H1": {"room": "LivingRoom", "protocols": ["Zigbee", "ZWave", "WiFi"], "max": 5},
            "H2": {"room": "Bedroom", "protocols": ["Bluetooth"], "max": 5}
        },
        "devices": {
            "lamp1": {"types": ["SmartLight"], "protocols": ["Zigbee"], "room": "LivingRoom", "hub": "H1", "watts": 10, "waterproof": False},
            "therm1": {"types": ["Thermostat"], "protocols": ["Zigbee"], "room": "LivingRoom", "hub": "H1", "watts": 3, "waterproof": False},
            "lsens": {"types": ["Sensor"], "protocols": ["Zigbee"], "room": "LivingRoom", "hub": "H1", "watts": 1, "waterproof": False},
            "hsens": {"types": ["Sensor"], "protocols": ["ZWave"], "room": "Bathroom", "hub": "H1", "watts": 1, "waterproof": True},
            "plug1": {"types": ["SmartPlug"], "protocols": ["Zigbee"], "room": "Kitchen", "hub": "H1", "watts": 5, "waterproof": True, "max_w": 2500},
            "oven": {"types": ["HeavyAppliance"], "protocols": ["WiFi"], "room": "Kitchen", "watts": 2200, "waterproof": True, "plug": "plug1"},
            "cam1": {"types": ["Camera"], "protocols": ["WiFi"], "room": "LivingRoom", "watts": 6, "waterproof": False},
            "bedlamp": {"types": ["SmartLight"], "protocols": ["Bluetooth"], "room": "Bedroom", "hub": "H2", "watts": 8, "waterproof": False}
        }
    }


# ------------------------- RULE CHECKS -----------------------

def check_connectivity(house):
    issues = []
    for name, device in house["devices"].items():
        protocols = device.get("protocols", [])
        protocol = protocols[0] if len(protocols) == 1 else None
        hub = house["hubs"].get(device.get("hub"))
        room = device.get("room")

        if any(t not in SUB for t in device.get("types", [])):
            issues.append(("R17", f"{name}: unknown device class"))
        if len(protocols) != 1:
            issues.append(("R1", f"{name}: must have exactly one protocol"))
        if room not in house["rooms"]:
            issues.append(("R2", f"{name}: invalid room"))
        if protocol in NEEDS_HUB and not hub:
            issues.append(("R3", f"{name}: hub required"))
        if protocol and hub and protocol not in hub["protocols"]:
            issues.append(("R4", f"{name}: protocol not supported by hub"))
        if protocol == "Bluetooth" and hub and hub["room"] != room:
            issues.append(("R5", f"{name}: Bluetooth hub must be in the same room"))
    return issues


def check_restrictions(house):
    issues = []
    devices = house["devices"]

    for name, device in devices.items():
        room = device.get("room")
        room_type = house["rooms"].get(room, {}).get("type")
        types = device.get("types", [])

        for first, second in DISJOINT:
            if any(is_a(t, first) for t in types) and any(is_a(t, second) for t in types):
                issues.append(("R6", f"{name}: disjoint classes combined"))

        if any(is_a(t, "Camera") for t in types) and room_type == "Bathroom":
            issues.append(("R7", f"{name}: camera in Bathroom"))
        if device.get("outdoor_only") and room_type != "Garden":
            issues.append(("R8", f"{name}: outdoor device is not in Garden"))
        if not device.get("waterproof") and (room_type in WET_ROOMS or room in house["humid"]):
            issues.append(("R9", f"{name}: not waterproof in a wet/humid room"))

        if any(is_a(t, "HeavyAppliance") for t in types):
            plug = devices.get(device.get("plug"))
            if not plug:
                issues.append(("R10", f"{name}: SmartPlug required"))
            elif not plug.get("types") or not is_a(plug["types"][0], "SmartPlug"):
                issues.append(("R11", f"{name}: selected plug is not a SmartPlug"))
            elif device.get("watts", 0) > plug.get("max_w", 0):
                issues.append(("R10", f"{name}: exceeds plug power limit"))
    return issues


def check_limits(house):
    issues = []
    devices = house["devices"]

    for room, info in house["rooms"].items():
        room_devices = [d for d in devices.values() if d.get("room") == room]

        if sum(d.get("watts", 0) for d in room_devices) > info["limit"]:
            issues.append(("R12", f"{room}: room power limit exceeded"))

        thermostats = [d for d in room_devices
                       if any(is_a(t, "Thermostat") for t in d.get("types", []))]
        has_sensor = any(is_a(t, "Sensor") for d in room_devices for t in d.get("types", []))

        if len(thermostats) > 1:
            issues.append(("R15", f"{room}: more than one thermostat"))
        if thermostats and not has_sensor:
            issues.append(("R16", f"{room}: thermostat needs a sensor"))

    if sum(d.get("watts", 0) for d in devices.values()) > house["house_limit"]:
        issues.append(("R13", "House power limit exceeded"))

    for hub, info in house["hubs"].items():
        if sum(d.get("hub") == hub for d in devices.values()) > info["max"]:
            issues.append(("R14", f"{hub}: hub capacity exceeded"))
        if info["room"] not in house["rooms"]:
            issues.append(("R18", f"{hub}: invalid hub room"))
    return issues


def violations(house):
    return check_connectivity(house) + check_restrictions(house) + check_limits(house)


# ------------------------- TEST CASES ------------------------

def add_device(**changes):
    device = {"types": ["SmartLight"], "protocols": ["WiFi"],
              "room": "LivingRoom", "watts": 5, "waterproof": True}
    device.update(changes)
    return lambda house: house["devices"].update({"test_device": device})


TESTS = [
    ("T01 Base house", lambda h: None, None),
    ("T02 Zigbee without hub", add_device(protocols=["Zigbee"]), "R3"),
    ("T03 Hub does not support protocol", add_device(protocols=["Bluetooth"], hub="H1"), "R4"),
    ("T04 Bluetooth hub in another room", add_device(protocols=["Bluetooth"], hub="H2"), "R5"),
    ("T05 Camera in Bathroom", add_device(types=["Camera"], room="Bathroom"), "R7"),
    ("T06 Disjoint classes", add_device(types=["Camera", "SmartLight"]), "R6"),
    ("T07 Outdoor device indoors", add_device(outdoor_only=True, room="Kitchen"), "R8"),
    ("T08 Non-waterproof device", add_device(room="Bathroom", waterproof=False), "R9"),
    ("T09 Weak plug", add_device(types=["HeavyAppliance"], watts=3000, room="Kitchen", plug="plug1"), "R10"),
    ("T10 Wrong plug", add_device(types=["HeavyAppliance"], watts=900, plug="lamp1"), "R11"),
    ("T11 Two thermostats", add_device(types=["Thermostat"]), "R15"),
    ("T12 Thermostat without sensor", add_device(types=["Thermostat"], room="Bedroom"), "R16"),
    ("T13 Hub over capacity", add_device(protocols=["Zigbee"], hub="H1"), "R14"),
    ("T14 Two protocols", add_device(protocols=["WiFi", "Zigbee"]), "R1"),
    ("T15 Invalid room", add_device(room="Attic"), "R2"),
    ("T16 Room power overload", add_device(types=["Appliance"], watts=1500, room="Kitchen"), "R12"),
    ("T17 House power overload", add_device(types=["Appliance"], watts=99999, room="Garden"), "R13"),
    ("T18 Unknown class", add_device(types=["Toaster"]), "R17")
]


def run_tests(base_house):
    results = []
    for name, change, expected in TESTS:
        house = copy.deepcopy(base_house)
        change(house)
        found = {rule for rule, _ in violations(house)}
        ok = (expected is None and not found) or (expected in found)
        results.append({
            "Test": name,
            "Expected": expected or "No violation",
            "Detected": ", ".join(sorted(found)) or "Consistent",
            "Result": "PASS" if ok else "FAIL"
        })
    return results


# ------------------------- APP -------------------------------

limit, humid = load_dataset()
house = build_house(limit, humid)

st.sidebar.title("🏠 Smart Home Reasoner")
page = st.sidebar.radio("Menu", ["My House", "Check a Device", "Tests", "Rules"])


# ---- My House ----
if page == "My House":
    st.title("My House")

    issues = violations(house)
    if issues:
        st.error(f"{len(issues)} rule violation(s) found.")
        st.dataframe(
            pd.DataFrame([{"Rule": r, "Problem": m, "Meaning": RULES[r]} for r, m in issues]),
            width="stretch", hide_index=True
        )
    else:
        st.success("Everything is consistent.")

    st.subheader("Devices")
    st.dataframe(pd.DataFrame([
        {
            "Device": name,
            "Class": ", ".join(d["types"]),
            "Room": d["room"],
            "Protocol": ", ".join(d["protocols"]),
            "Hub": d.get("hub", "No hub"),
            "Power (W)": d["watts"],
            "Waterproof": "Yes" if d["waterproof"] else "No"
        }
        for name, d in house["devices"].items()
    ]), width="stretch", hide_index=True)

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Rooms")
        st.dataframe(pd.DataFrame([
            {
                "Room": room,
                "Used (W)": sum(d["watts"] for d in house["devices"].values() if d["room"] == room),
                "Limit (W)": info["limit"]
            }
            for room, info in house["rooms"].items()
        ]), width="stretch", hide_index=True)

    with col2:
        st.subheader("Hubs")
        st.dataframe(pd.DataFrame([
            {
                "Hub": hub,
                "Room": info["room"],
                "Devices": sum(d.get("hub") == hub for d in house["devices"].values()),
                "Capacity": info["max"]
            }
            for hub, info in house["hubs"].items()
        ]), width="stretch", hide_index=True)


# ---- Check a Device ----
elif page == "Check a Device":
    st.title("Check a Device")

    with st.form("check_device"):
        col1, col2 = st.columns(2)

        with col1:
            name = st.text_input("Device name", value="new_device")
            device_class = st.selectbox("Class", [
                "SmartLight", "Thermostat", "Camera", "Sensor",
                "SmartPlug", "Appliance", "HeavyAppliance"
            ])
            room = st.selectbox("Room", list(house["rooms"]))
            protocol = st.selectbox("Protocol", PROTOCOLS)

        with col2:
            hub = st.selectbox("Hub", ["No hub"] + list(house["hubs"]))
            watts = st.number_input("Power (W)", min_value=0, max_value=100000, value=10)
            plug = st.selectbox("SmartPlug (heavy appliances)", ["None"] + list(house["devices"]))
            waterproof = st.checkbox("Waterproof", value=True)
            outdoor = st.checkbox("Outdoor-only", value=False)

        check = st.form_submit_button("Check", type="primary")

    if check:
        name = name.strip() or "new_device"

        if name in house["devices"]:
            st.warning("This device name already exists.")
        else:
            device = {
                "types": [device_class], "protocols": [protocol],
                "room": room, "watts": watts, "waterproof": waterproof
            }
            if hub != "No hub":
                device["hub"] = hub
            if outdoor:
                device["outdoor_only"] = True
            if plug != "None":
                device["plug"] = plug

            test_house = copy.deepcopy(house)
            test_house["devices"][name] = device
            issues = violations(test_house)

            if issues:
                st.error("Not compatible")
                for rule, message in issues:
                    st.write(f"**{rule}** – {RULES[rule]}")
                    st.caption(message)
            else:
                st.success("Compatible")


# ---- Tests ----
elif page == "Tests":
    st.title("Tests")

    if st.button("Run all 18 tests", type="primary"):
        results = run_tests(house)
        passed = sum(r["Result"] == "PASS" for r in results)

        if passed == len(results):
            st.success(f"All tests passed ({passed}/{len(results)})")
        else:
            st.warning(f"{passed}/{len(results)} tests passed")

        st.dataframe(pd.DataFrame(results), width="stretch", hide_index=True)


# ---- Rules ----
elif page == "Rules":
    st.title("Rules")
    st.dataframe(
        pd.DataFrame([{"Rule": r, "Description": d} for r, d in RULES.items()]),
        width="stretch", hide_index=True
    )
