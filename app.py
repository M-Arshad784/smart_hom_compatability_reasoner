import os
import csv
import copy
import streamlit as st
import pandas as pd

# ============================================================
# SMART HOME DEVICE COMPATIBILITY REASONER
# Simple single-file Streamlit application
# ============================================================

st.set_page_config(
    page_title="Smart Home Compatibility Reasoner",
    page_icon="🏠",
    layout="wide"
)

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
    """Return (house power limit, humid rooms). Uses defaults if no CSV."""
    columns = {
        "RH_1": "Kitchen",
        "RH_2": "LivingRoom",
        "RH_3": "Laundry",
        "RH_5": "Bathroom",
        "RH_9": "Bedroom"
    }
    default = (5000, set(WET_ROOMS))

    if not os.path.exists(path):
        return default

    try:
        peak = 0.0
        totals = dict.fromkeys(columns, 0.0)
        count = 0

        with open(path, "r", newline="", encoding="utf-8-sig") as file:
            for row in csv.DictReader(file):
                try:
                    appliance = float(row["Appliances"])
                    humidity = {col: float(row[col]) for col in columns}
                except (KeyError, TypeError, ValueError):
                    continue
                peak = max(peak, appliance)
                for col, value in humidity.items():
                    totals[col] += value
                count += 1

        if count == 0:
            return default

        humid_rooms = {
            columns[col] for col in columns
            if totals[col] / count > humid_limit
        }
        return peak * 6, humid_rooms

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
            issues.append(("R9", f"{name}: device is not waterproof"))

        if any(is_a(t, "HeavyAppliance") for t in types):
            plug = devices.get(device.get("plug"))
            if not plug:
                issues.append(("R10", f"{name}: SmartPlug required"))
            elif not plug.get("types") or not is_a(plug["types"][0], "SmartPlug"):
                issues.append(("R11", f"{name}: selected plug is not a SmartPlug"))
            elif device.get("watts", 0) > plug.get("max_w", 0):
                issues.append(("R10", f"{name}: appliance exceeds plug power limit"))
    return issues


def check_limits(house):
    issues = []
    devices = house["devices"]

    for room, info in house["rooms"].items():
        room_devices = [d for d in devices.values() if d.get("room") == room]
        power = sum(d.get("watts", 0) for d in room_devices)
        if power > info["limit"]:
            issues.append(("R12", f"{room}: room power limit exceeded"))

        thermostats = [d for d in room_devices if any(is_a(t, "Thermostat") for t in d.get("types", []))]
        sensors_exist = any(is_a(t, "Sensor") for d in room_devices for t in d.get("types", []))
        if len(thermostats) > 1:
            issues.append(("R15", f"{room}: more than one thermostat"))
        if thermostats and not sensors_exist:
            issues.append(("R16", f"{room}: thermostat needs a sensor"))

    total_power = sum(d.get("watts", 0) for d in devices.values())
    if total_power > house["house_limit"]:
        issues.append(("R13", "House power limit exceeded"))

    for hub, info in house["hubs"].items():
        connected = sum(d.get("hub") == hub for d in devices.values())
        if connected > info["max"]:
            issues.append(("R14", f"{hub}: hub capacity exceeded"))
        if info["room"] not in house["rooms"]:
            issues.append(("R18", f"{hub}: invalid hub room"))
    return issues


def violations(house):
    return check_connectivity(house) + check_restrictions(house) + check_limits(house)


# ------------------------- TEST CASES ------------------------

def add_device(**changes):
    device = {
        "types": ["SmartLight"], "protocols": ["WiFi"],
        "room": "LivingRoom", "watts": 5, "waterproof": True
    }
    device.update(changes)
    return lambda house: house["devices"].update({"test_device": device})


def make_test(change, base_house):
    test_house = copy.deepcopy(base_house)
    if change:
        change(test_house)
    return test_house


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


# ------------------------- DESIGN (dark blue, white text) ----

st.markdown("""
<style>
/* ----- Backgrounds ----- */
.stApp { background-color: #0b1120; }
[data-testid="stSidebar"] { background-color: #111827; }
[data-testid="stHeader"] { background: transparent; }
.block-container { padding-top: 1.5rem; padding-bottom: 2rem; }

/* ----- ALL text white ----- */
.stApp, .stApp p, .stApp span, .stApp div, .stApp label, .stApp li,
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp h5, .stApp h6,
.stApp strong, .stApp small,
[data-testid="stMarkdownContainer"] *,
[data-testid="stCaptionContainer"] *,
[data-testid="stWidgetLabel"] *,
[data-testid="stMetricLabel"] *,
[data-testid="stMetricValue"] *,
[data-testid="stSidebar"] *,
[data-testid="stExpander"] summary *,
[data-testid="stRadio"] *,
[data-testid="stCheckbox"] * {
    color: #f8fafc !important;
}

/* ----- Metric cards ----- */
div[data-testid="stMetric"] {
    background: #172033; border: 1px solid #334155;
    padding: 12px; border-radius: 10px;
}

/* ----- Inputs: dark box, white text ----- */
div[data-baseweb="input"], div[data-baseweb="base-input"],
div[data-baseweb="select"] > div, div[data-baseweb="textarea"] {
    background-color: #1e293b !important;
    border-color: #475569 !important;
}
input, textarea {
    color: #ffffff !important;
    -webkit-text-fill-color: #ffffff !important;
    background-color: #1e293b !important;
}
input::placeholder {
    color: #cbd5e1 !important;
    -webkit-text-fill-color: #cbd5e1 !important;
}
div[data-baseweb="select"] svg { fill: #ffffff !important; }

/* ----- Dropdown lists ----- */
div[data-baseweb="popover"] ul, div[data-baseweb="menu"] {
    background-color: #1e293b !important;
}
div[data-baseweb="popover"] li, div[data-baseweb="popover"] li * {
    background-color: #1e293b !important;
    color: #ffffff !important;
}
div[data-baseweb="popover"] li:hover { background-color: #334155 !important; }

/* ----- Expander and forms ----- */
[data-testid="stExpander"] {
    background: #172033; border: 1px solid #334155; border-radius: 10px;
}
[data-testid="stForm"] { border: 1px solid #334155; border-radius: 10px; }

/* ----- Buttons ----- */
div.stButton > button, div.stDownloadButton > button, div.stFormSubmitButton > button {
    border-radius: 8px; font-weight: 600;
    background-color: #1e293b; border: 1px solid #475569;
}
div.stButton > button *, div.stDownloadButton > button *, div.stFormSubmitButton > button * {
    color: #ffffff !important;
}
div.stButton > button:hover, div.stDownloadButton > button:hover,
div.stFormSubmitButton > button:hover {
    border-color: #60a5fa; background-color: #334155;
}
button[kind="primary"], button[kind="primaryFormSubmit"] {
    background-color: #2563eb !important; border-color: #2563eb !important;
}

/* ----- Message boxes: dark text on light background ----- */
.stApp .msg-box, .stApp .msg-box * { color: #0b1120 !important; }
.msg-box {
    padding: 14px 16px; border-radius: 10px; margin: 8px 0 12px 0;
    font-weight: 600; border-left: 6px solid;
}
.msg-success { background: #bbf7d0; border-color: #16a34a; }
.msg-warning { background: #fde68a; border-color: #d97706; }
.msg-error   { background: #fecaca; border-color: #dc2626; }
</style>
""", unsafe_allow_html=True)


def box(kind, text):
    st.markdown(f'<div class="msg-box msg-{kind}">{text}</div>', unsafe_allow_html=True)


# ------------------------- SIDEBAR ---------------------------

limit, humid = load_dataset()
house = build_house(limit, humid)

if "devices" not in st.session_state:
    st.session_state.devices = house["devices"]
house["devices"] = st.session_state.devices

st.sidebar.title("🏠 Smart Home Reasoner")
page = st.sidebar.radio(
    "Choose a page",
    ["Dashboard", "Devices", "Check a Device", "Test Cases", "Rules"]
)

all_issues = violations(house)
total_power = sum(d.get("watts", 0) for d in house["devices"].values())


# ------------------------- DASHBOARD -------------------------

if page == "Dashboard":
    st.title("Smart Home Dashboard")

    a, b, c, d = st.columns(4)
    a.metric("Devices", len(house["devices"]))
    b.metric("Rooms", len(house["rooms"]))
    c.metric("Hubs", len(house["hubs"]))
    d.metric("Power used", f"{total_power:,.0f} W")

    st.subheader("System status")
    if all_issues:
        box("error", f"{len(all_issues)} rule violation(s) found.")
        issue_df = pd.DataFrame([
            {"Rule": rule, "Problem": message, "Explanation": RULES[rule]}
            for rule, message in all_issues
        ])
        st.dataframe(issue_df, width="stretch", hide_index=True)
    else:
        box("success", "Everything is consistent. No rule violations found.")

    st.subheader("Power by room")
    room_rows = []
    for room, info in house["rooms"].items():
        used = sum(d.get("watts", 0) for d in house["devices"].values() if d.get("room") == room)
        room_rows.append({"Room": room, "Used (W)": used, "Limit (W)": info["limit"]})
    room_df = pd.DataFrame(room_rows)
    st.dataframe(room_df, width="stretch", hide_index=True)
    st.bar_chart(room_df.set_index("Room")["Used (W)"])

    st.subheader("Hub status")
    hub_rows = []
    for hub, info in house["hubs"].items():
        connected = [name for name, device in house["devices"].items() if device.get("hub") == hub]
        hub_rows.append({
            "Hub": hub, "Room": info["room"],
            "Connected devices": len(connected), "Capacity": info["max"]
        })
    st.dataframe(pd.DataFrame(hub_rows), width="stretch", hide_index=True)


# ------------------------- DEVICES ---------------------------

elif page == "Devices":
    st.title("Device List")

    if "flash" in st.session_state:
        kind, text = st.session_state.pop("flash")
        box(kind, text)

    device_rows = []
    for name, device in house["devices"].items():
        device_rows.append({
            "Device": name,
            "Class": ", ".join(device.get("types", [])),
            "Room": device.get("room", "-"),
            "Protocol": ", ".join(device.get("protocols", [])),
            "Hub": device.get("hub", "No hub"),
            "Power (W)": device.get("watts", 0),
            "Waterproof": "Yes" if device.get("waterproof") else "No"
        })
    st.dataframe(pd.DataFrame(device_rows), width="stretch", hide_index=True)

    # ---------- Add ----------
    with st.expander("Add a device"):
        with st.form("add_device_form"):
            name = st.text_input("Device ID", placeholder="e.g. lamp2")
            device_class = st.selectbox("Device class", list(SUB.keys()) + ["Toaster"])
            room = st.selectbox("Room", list(house["rooms"].keys()))
            protocol = st.selectbox("Protocol", ["WiFi", "Zigbee", "ZWave", "Bluetooth"])
            hub = st.selectbox("Hub", ["No hub"] + list(house["hubs"].keys()))
            watts = st.number_input("Power (W)", min_value=0, max_value=100000, value=10)
            waterproof = st.checkbox("Waterproof", value=True)
            outdoor = st.checkbox("Outdoor-only", value=False)
            submitted = st.form_submit_button("Add device")

        if submitted:
            clean_name = name.strip()
            if not clean_name:
                box("warning", "Enter a device ID.")
            elif clean_name in house["devices"]:
                box("warning", "This device ID already exists.")
            else:
                new_device = {
                    "types": [device_class], "protocols": [protocol],
                    "room": room, "watts": watts, "waterproof": waterproof
                }
                if hub != "No hub":
                    new_device["hub"] = hub
                if outdoor:
                    new_device["outdoor_only"] = True
                st.session_state.devices[clean_name] = new_device
                st.session_state.flash = ("success", f"Device '{clean_name}' added.")
                st.rerun()

    # ---------- Edit / Delete ----------
    with st.expander("Update or delete a device"):
        names = list(house["devices"].keys())

        if not names:
            box("warning", "There are no devices.")
        else:
            selected = st.selectbox("Select a device", names)
            dev = house["devices"][selected]

            class_options = list(SUB.keys()) + ["Toaster"]
            current_class = dev["types"][0] if dev.get("types") else "SmartLight"
            if current_class not in class_options:
                class_options.append(current_class)

            protocol_options = ["WiFi", "Zigbee", "ZWave", "Bluetooth"]
            current_protocol = dev["protocols"][0] if dev.get("protocols") else "WiFi"
            if current_protocol not in protocol_options:
                protocol_options.append(current_protocol)

            room_options = list(house["rooms"].keys())
            hub_options = ["No hub"] + list(house["hubs"].keys())
            plug_options = ["None"] + [n for n in names if n != selected]

            def pick(options, value, default=0):
                return options.index(value) if value in options else default

            with st.form(f"edit_form_{selected}"):
                col1, col2 = st.columns(2)

                with col1:
                    new_class = st.selectbox(
                        "Device class", class_options,
                        index=pick(class_options, current_class), key=f"class_{selected}")
                    new_room = st.selectbox(
                        "Room", room_options,
                        index=pick(room_options, dev.get("room")), key=f"room_{selected}")
                    new_protocol = st.selectbox(
                        "Protocol", protocol_options,
                        index=pick(protocol_options, current_protocol), key=f"proto_{selected}")
                    new_hub = st.selectbox(
                        "Hub", hub_options,
                        index=pick(hub_options, dev.get("hub", "No hub")), key=f"hub_{selected}")

                with col2:
                    new_watts = st.number_input(
                        "Power (W)", min_value=0, max_value=100000,
                        value=int(dev.get("watts", 0)), key=f"watts_{selected}")
                    new_waterproof = st.checkbox(
                        "Waterproof", value=bool(dev.get("waterproof")), key=f"wp_{selected}")
                    new_outdoor = st.checkbox(
                        "Outdoor-only", value=bool(dev.get("outdoor_only")), key=f"out_{selected}")
                    new_plug = st.selectbox(
                        "SmartPlug (heavy appliances)", plug_options,
                        index=pick(plug_options, dev.get("plug", "None")), key=f"plug_{selected}")
                    new_max_w = st.number_input(
                        "Plug max power (W)", min_value=0, max_value=100000,
                        value=int(dev.get("max_w", 0)), key=f"maxw_{selected}")

                b1, b2 = st.columns(2)
                update = b1.form_submit_button("Update device", type="primary")
                delete = b2.form_submit_button("Delete device")

            if update:
                updated = dict(dev)
                updated["types"] = [new_class]
                updated["protocols"] = [new_protocol]
                updated["room"] = new_room
                updated["watts"] = new_watts
                updated["waterproof"] = new_waterproof

                for key, value in [("hub", new_hub != "No hub" and new_hub),
                                   ("outdoor_only", new_outdoor and True),
                                   ("plug", new_plug != "None" and new_plug),
                                   ("max_w", new_max_w > 0 and new_max_w)]:
                    if value:
                        updated[key] = value
                    else:
                        updated.pop(key, None)

                st.session_state.devices[selected] = updated
                st.session_state.flash = ("success", f"Device '{selected}' updated.")
                st.rerun()

            if delete:
                del st.session_state.devices[selected]
                st.session_state.flash = ("success", f"Device '{selected}' deleted.")
                st.rerun()

    if st.button("Reset devices to original"):
        st.session_state.devices = build_house(limit, humid)["devices"]
        st.session_state.flash = ("success", "Devices reset to original.")
        st.rerun()


# ------------------------- DEVICE CHECKER --------------------

elif page == "Check a Device":
    st.title("Check Device Compatibility")

    with st.form("check_device_form"):
        name = st.text_input("Device ID", value="new_device")
        col1, col2 = st.columns(2)
        with col1:
            device_class = st.selectbox("Device class", [
                "SmartLight", "Thermostat", "Camera", "Sensor",
                "SmartPlug", "Appliance", "HeavyAppliance", "Toaster"
            ])
            room = st.selectbox("Room", list(house["rooms"].keys()) + ["Attic"])
            protocol = st.selectbox("Protocol", ["WiFi", "Zigbee", "ZWave", "Bluetooth"])
            hub = st.selectbox("Hub", ["No hub"] + list(house["hubs"].keys()))
        with col2:
            watts = st.number_input("Power (W)", min_value=0, max_value=100000, value=10)
            waterproof = st.checkbox("Waterproof", value=True)
            outdoor = st.checkbox("Outdoor-only", value=False)
            plug = st.selectbox("SmartPlug for heavy appliance", ["None"] + list(house["devices"].keys()))
        check = st.form_submit_button("Check device")

    if check:
        clean_name = name.strip()
        if not clean_name:
            box("warning", "Enter a device ID.")
        elif clean_name in house["devices"]:
            box("warning", "This device ID already exists.")
        else:
            test_house = copy.deepcopy(house)
            new_device = {
                "types": [device_class], "protocols": [protocol],
                "room": room, "watts": watts, "waterproof": waterproof
            }
            if hub != "No hub":
                new_device["hub"] = hub
            if outdoor:
                new_device["outdoor_only"] = True
            if plug != "None":
                new_device["plug"] = plug
            test_house["devices"][clean_name] = new_device

            issues = violations(test_house)
            st.divider()
            if issues:
                box("error", f"Not compatible: {len(issues)} rule violation(s) found.")
                for rule, message in issues:
                    st.write(f"**{rule} — {RULES[rule]}**")
                    st.caption(message)
            else:
                box("success", "Compatible! No rule violations found.")


# ------------------------- TEST CASES ------------------------

elif page == "Test Cases":
    st.title("Consistency Tests")

    if st.button("Run all 18 tests", type="primary"):
        results = []
        passed = 0
        for test_name, change, expected in TESTS:
            test_house = make_test(change, house)
            found = {rule for rule, message in violations(test_house)}
            success = (expected is None and not found) or (expected is not None and expected in found)
            passed += int(success)
            results.append({
                "Test": test_name,
                "Expected": expected or "No violation",
                "Detected": ", ".join(sorted(found)) or "Consistent",
                "Result": "PASS" if success else "FAIL"
            })
        st.session_state.test_results = results
        st.session_state.test_passed = passed

    if "test_results" in st.session_state:
        results_df = pd.DataFrame(st.session_state.test_results)
        passed = st.session_state.test_passed
        x, y, z = st.columns(3)
        x.metric("Passed", f"{passed}/18")
        y.metric("Failed", 18 - passed)
        z.metric("Success rate", f"{passed / 18 * 100:.1f}%")
        if passed == 18:
            box("success", "All 18 tests passed.")
        else:
            box("warning", "Some tests failed.")
        st.dataframe(results_df, width="stretch", hide_index=True)
        st.download_button(
            "Download test report",
            results_df.to_csv(index=False).encode("utf-8"),
            file_name="smart_home_test_report.csv",
            mime="text/csv"
        )


# ------------------------- RULES -----------------------------

elif page == "Rules":
    st.title("Rules (R1–R18)")
    for rule, description in RULES.items():
        st.write(f"**{rule}:** {description}")
