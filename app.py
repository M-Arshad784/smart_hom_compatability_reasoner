import os
import csv
import copy
import streamlit as st
import pandas as pd

# ============================================================
# SMART HOME DEVICE COMPATIBILITY REASONER
# Single-file Streamlit application
# ============================================================

st.set_page_config(
    page_title="Smart Home Compatibility Reasoner",
    page_icon="🏠",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ------------------------- DAY 1 -----------------------------
# Classes and inheritance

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

def is_a(cls, target):
    while cls:
        if cls == target:
            return True
        cls = SUB.get(cls)
    return False


# ------------------------- DAY 2 -----------------------------
# Dataset preparation

def load_dataset(uploaded_file=None, path="energydata_complete.csv", humid_limit=45):
    """Load the energy dataset and calculate house power/humidity settings.

    Returns: (house_power_limit, humid_rooms, source_description, valid_rows)
    Falls back to safe default values if the CSV is missing or invalid.
    """
    cols = {
        "RH_1": "Kitchen",
        "RH_2": "LivingRoom",
        "RH_3": "Laundry",
        "RH_5": "Bathroom",
        "RH_9": "Bedroom",
    }

    try:
        # Streamlit UploadedFile is a file-like object containing bytes.
        if uploaded_file is not None:
            uploaded_file.seek(0)
            csv_text = uploaded_file.getvalue().decode("utf-8-sig")
            reader = csv.DictReader(csv_text.splitlines())
            source = uploaded_file.name

        # Otherwise, use the CSV beside app.py if it exists.
        elif os.path.exists(path):
            csv_file = open(path, mode="r", newline="", encoding="utf-8-sig")
            reader = csv.DictReader(csv_file)
            source = path

        # No dataset: use defaults.
        else:
            return 5000, set(WET_ROOMS), "Default values (CSV not found)", 0

        peak = 0.0
        sums = dict.fromkeys(cols, 0.0)
        valid_rows = 0

        for row in reader:
            try:
                appliance_value = float(row["Appliances"])
                humidity_values = {column: float(row[column]) for column in cols}
            except (KeyError, TypeError, ValueError):
                # Skip rows with missing or non-numeric required values.
                continue

            peak = max(peak, appliance_value)
            for column, value in humidity_values.items():
                sums[column] += value
            valid_rows += 1

        # Close only a file opened from the local filesystem.
        if uploaded_file is None and "csv_file" in locals():
            csv_file.close()

        if valid_rows == 0:
            return 5000, set(WET_ROOMS), "Default values (no valid rows)", 0

        humid_rooms = {
            cols[column]
            for column in cols
            if sums[column] / valid_rows > humid_limit
        }

        return peak * 6, humid_rooms, source, valid_rows

    except (OSError, UnicodeDecodeError, csv.Error, AttributeError) as exc:
        return 5000, set(WET_ROOMS), f"Default values (CSV error: {exc})", 0


# ------------------------- DAY 3 -----------------------------
# Individuals and object properties

def build_house(house_limit, humid):
    return {
        "house_limit": house_limit,
        "humid": set(humid),
        "rooms": {
            r: {"type": r, "limit": l}
            for r, l in [
                ("Kitchen", 3500), ("LivingRoom", 2000),
                ("Bathroom", 2000), ("Laundry", 3500),
                ("Bedroom", 2000), ("Garden", 1500)
            ]
        },
        "hubs": {
            "H1": {"room": "LivingRoom",
                   "protocols": ["Zigbee", "ZWave", "WiFi"], "max": 5},
            "H2": {"room": "Bedroom",
                   "protocols": ["Bluetooth"], "max": 5}
        },
        "devices": {
            "lamp1": dict(types=["SmartLight"], protocols=["Zigbee"],
                          room="LivingRoom", hub="H1", watts=10, waterproof=False),
            "therm1": dict(types=["Thermostat"], protocols=["Zigbee"],
                           room="LivingRoom", hub="H1", watts=3, waterproof=False),
            "lsens": dict(types=["Sensor"], protocols=["Zigbee"],
                          room="LivingRoom", hub="H1", watts=1, waterproof=False),
            "hsens": dict(types=["Sensor"], protocols=["ZWave"],
                          room="Bathroom", hub="H1", watts=1, waterproof=True),
            "plug1": dict(types=["SmartPlug"], protocols=["Zigbee"],
                          room="Kitchen", hub="H1", watts=5,
                          waterproof=True, max_w=2500),
            "oven": dict(types=["HeavyAppliance"], protocols=["WiFi"],
                         room="Kitchen", watts=2200, waterproof=True, plug="plug1"),
            "cam1": dict(types=["Camera"], protocols=["WiFi"],
                         room="LivingRoom", watts=6, waterproof=False),
            "bedlamp": dict(types=["SmartLight"], protocols=["Bluetooth"],
                            room="Bedroom", hub="H2", watts=8, waterproof=False)
        }
    }


def instances_of(O, cls):
    result = []
    for n, d in O["devices"].items():
        for t in d["types"]:
            if is_a(t, cls):
                result.append(n)
                break
    return result


# ------------------------- DAY 4 -----------------------------
# Connectivity rules

def check_connectivity(O):
    out = []
    D = O["devices"]

    for n, d in D.items():
        protocols = d.get("protocols", [])
        p = protocols[0] if len(protocols) == 1 else None
        hub = O["hubs"].get(d.get("hub"))
        room = d.get("room")

        if any(t not in SUB for t in d.get("types", [])):
            out.append(("R17", f"{n}: unknown class"))

        if len(protocols) != 1:
            out.append(("R1", f"{n}: must have one protocol"))

        if room not in O["rooms"]:
            out.append(("R2", f"{n}: invalid room"))

        if p in NEEDS_HUB and not hub:
            out.append(("R3", f"{n}: hub required"))

        if p and hub and p not in hub["protocols"]:
            out.append(("R4", f"{n}: protocol not supported"))

        if p == "Bluetooth" and hub and hub["room"] != room:
            out.append(("R5", f"{n}: Bluetooth hub must be in same room"))

    return out


def compatible(O, dev, hub):
    d = O["devices"][dev]
    h = O["hubs"][hub]
    protocols = d.get("protocols", [])
    if len(protocols) != 1:
        return False
    p = protocols[0]
    return p in h["protocols"] and (
        p != "Bluetooth" or h["room"] == d["room"]
    )


# ------------------------- DAY 5 -----------------------------
# Restriction rules

def check_restrictions(O):
    out = []
    D = O["devices"]

    for n, d in D.items():
        room = d.get("room")
        rtype = O["rooms"].get(room, {}).get("type")

        for a, b in DISJOINT:
            if any(is_a(t, a) for t in d.get("types", [])) and \
               any(is_a(t, b) for t in d.get("types", [])):
                out.append(("R6", f"{n}: disjoint classes"))

        if any(is_a(t, "Camera") for t in d.get("types", [])) and rtype == "Bathroom":
            out.append(("R7", f"{n}: camera in bathroom"))

        if d.get("outdoor_only") and rtype != "Garden":
            out.append(("R8", f"{n}: outdoor device indoors"))

        if not d.get("waterproof") and \
           (rtype in WET_ROOMS or room in O["humid"]):
            out.append(("R9", f"{n}: non-waterproof device"))

        if any(is_a(t, "HeavyAppliance") for t in d.get("types", [])):
            plug = D.get(d.get("plug"))

            if not plug:
                out.append(("R10", f"{n}: smart plug required"))
            elif not plug.get("types") or not is_a(plug["types"][0], "SmartPlug"):
                out.append(("R11", f"{n}: invalid plug"))
            elif d.get("watts", 0) > plug.get("max_w", 0):
                out.append(("R10", f"{n}: plug power limit exceeded"))

    return out


# ------------------------- DAY 6 -----------------------------
# Power and cardinality rules

def check_limits(O):
    out = []
    D = O["devices"]

    for r, info in O["rooms"].items():
        devices = [d for d in D.values() if d.get("room") == r]

        if sum(d.get("watts", 0) for d in devices) > info["limit"]:
            out.append(("R12", f"{r}: room power exceeded"))

        thermo = [
            d for d in devices
            if any(is_a(t, "Thermostat") for t in d.get("types", []))
        ]

        if len(thermo) > 1:
            out.append(("R15", f"{r}: multiple thermostats"))

        if thermo and not any(
            is_a(t, "Sensor")
            for d in devices for t in d.get("types", [])
        ):
            out.append(("R16", f"{r}: sensor required"))

    if sum(d.get("watts", 0) for d in D.values()) > O["house_limit"]:
        out.append(("R13", "House power exceeded"))

    for h, info in O["hubs"].items():
        count = sum(d.get("hub") == h for d in D.values())
        if count > info["max"]:
            out.append(("R14", f"{h}: hub capacity exceeded"))
        if info["room"] not in O["rooms"]:
            out.append(("R18", f"{h}: invalid hub room"))

    return out


def violations(O):
    return (
        check_connectivity(O)
        + check_restrictions(O)
        + check_limits(O)
    )


# ------------------------- DAY 7 -----------------------------
# Test cases

def add(**kw):
    dev = dict(
        types=["SmartLight"], protocols=["WiFi"],
        room="LivingRoom", watts=5, waterproof=True
    )
    dev.update(kw)
    return lambda O: O["devices"].update({"new": dev})


def faulty(change, base_house):
    O = copy.deepcopy(base_house)
    if change is not None:
        change(O)
    return O


TESTS = [
    ("T01 Base house", lambda O: None, None),
    ("T02 Zigbee without hub", add(protocols=["Zigbee"]), "R3"),
    ("T03 Hub lacks protocol", add(protocols=["Bluetooth"], hub="H1"), "R4"),
    ("T04 Bluetooth other room", add(protocols=["Bluetooth"], hub="H2"), "R5"),
    ("T05 Camera in bathroom", add(types=["Camera"], room="Bathroom"), "R7"),
    ("T06 Disjoint classes", add(types=["Camera", "SmartLight"]), "R6"),
    ("T07 Outdoor device indoors", add(outdoor_only=True, room="Kitchen"), "R8"),
    ("T08 Non-waterproof device", add(room="Bathroom", waterproof=False), "R9"),
    ("T09 Weak plug", add(types=["HeavyAppliance"], watts=3000, room="Kitchen", plug="plug1"), "R10"),
    ("T10 Wrong plug", add(types=["HeavyAppliance"], watts=900, plug="lamp1"), "R11"),
    ("T11 Two thermostats", add(types=["Thermostat"]), "R15"),
    ("T12 Thermostat without sensor", add(types=["Thermostat"], room="Bedroom"), "R16"),
    ("T13 Hub over capacity", add(protocols=["Zigbee"], hub="H1"), "R14"),
    ("T14 Two protocols", add(protocols=["WiFi", "Zigbee"]), "R1"),
    ("T15 Unknown room", add(room="Attic"), "R2"),
    ("T16 Room power overload", add(types=["Appliance"], watts=1500, room="Kitchen"), "R12"),
    ("T17 House power overload", add(types=["Appliance"], watts=99999, room="Garden"), "R13"),
    ("T18 Unknown class", add(types=["Toaster"]), "R17")
]

RULES = {
    "R1": "Device must have exactly one protocol",
    "R2": "Device must be in a valid room",
    "R3": "Zigbee/ZWave/Bluetooth needs a hub",
    "R4": "Hub must support device protocol",
    "R5": "Bluetooth hub must be in same room",
    "R6": "Disjoint classes cannot be combined",
    "R7": "Camera not allowed in Bathroom",
    "R8": "Outdoor device must be in Garden",
    "R9": "Non-waterproof device not allowed in wet rooms",
    "R10": "Heavy appliance needs a strong plug",
    "R11": "Plug must be a SmartPlug",
    "R12": "Room power limit must not be exceeded",
    "R13": "House power limit must not be exceeded",
    "R14": "Hub capacity must not be exceeded",
    "R15": "Only one thermostat per room",
    "R16": "Thermostat needs a sensor in same room",
    "R17": "Device must have a known class",
    "R18": "Hub must be in a valid room"
}


# ------------------------- STREAMLIT STYLE -------------------

st.markdown("""
<style>
    /* Main application background and default text */
    .stApp {
        background-color: #0b1120;
        color: #ffffff;
    }

    /* General text and headings */
    .stApp p,
    .stApp label,
    .stApp li,
    .stApp [data-testid="stWidgetLabel"],
    .stApp [data-testid="stMarkdownContainer"] p,
    .stApp [data-testid="stMarkdownContainer"] li {
        color: #f8fafc !important;
    }

    h1, h2, h3, h4, h5, h6 {
        color: #ffffff !important;
    }

    /* Sidebar */
    [data-testid="stSidebar"] {
        background-color: #111827;
    }

    [data-testid="stSidebar"] p,
    [data-testid="stSidebar"] label,
    [data-testid="stSidebar"] span,
    [data-testid="stSidebar"] div {
        color: #f8fafc;
    }

    /* Main content spacing */
    .block-container {
        padding-top: 1.7rem;
        padding-bottom: 2rem;
    }

    /* Metric cards */
    div[data-testid="stMetric"] {
        background-color: #172033;
        border: 1px solid #334155;
        padding: 15px;
        border-radius: 12px;
    }

    div[data-testid="stMetricLabel"] {
        color: #cbd5e1 !important;
    }

    div[data-testid="stMetricValue"],
    div[data-testid="stMetricDelta"] {
        color: #ffffff !important;
    }

    /* Text inputs and number inputs */
    div[data-baseweb="input"] input,
    div[data-baseweb="textarea"] textarea {
        color: #ffffff !important;
        background-color: #1e293b !important;
        -webkit-text-fill-color: #ffffff !important;
    }

    /* Select boxes */
    div[data-baseweb="select"] > div {
        background-color: #1e293b !important;
        color: #ffffff !important;
    }

    div[data-baseweb="select"] input {
        color: #ffffff !important;
        -webkit-text-fill-color: #ffffff !important;
    }

    /* Dataframes */
    [data-testid="stDataFrame"] {
        color: #ffffff !important;
    }

    /* Titles and muted text */
    .main-title {
        font-size: 2rem;
        font-weight: 750;
        color: #ffffff !important;
    }

    .sub-title,
    .small-muted {
        color: #cbd5e1 !important;
    }

    .sub-title {
        margin-top: -8px;
    }

    .small-muted {
        font-size: 0.88rem;
    }

    /* Buttons */
    div.stButton > button,
    div.stDownloadButton > button,
    div.stFormSubmitButton > button {
        border-radius: 9px;
        font-weight: 600;
        color: #ffffff !important;
    }

    /* Checkboxes and radio labels */
    [data-testid="stCheckbox"] label,
    [data-testid="stRadio"] label {
        color: #ffffff !important;
    }
</style>
""", unsafe_allow_html=True)


# ------------------------- LOAD HOUSE ------------------------

st.sidebar.title("🏠 Smart Home Reasoner")
st.sidebar.caption("Ontology-based device compatibility system")
uploaded_csv = st.sidebar.file_uploader(
    "Upload energydata_complete.csv (optional)",
    type=["csv"],
    help="If not uploaded, the app checks for energydata_complete.csv beside app.py."
)

limit, humid, dataset_source, row_count = load_dataset(uploaded_csv)
house = build_house(limit, humid)

# Allow the user to reset the base data if needed
if "extra_devices" not in st.session_state:
    st.session_state.extra_devices = {}

house["devices"].update(copy.deepcopy(st.session_state.extra_devices))

pages = [
    "Dashboard",
    "Devices",
    "Rooms & Hubs",
    "Compatibility Checker",
    "Consistency Tests",
    "Rules (R1–R18)"
]
page = st.sidebar.radio("NAVIGATION", pages)

st.sidebar.divider()
st.sidebar.caption("Dataset information")
st.sidebar.write(f"**Source:** {dataset_source}")
st.sidebar.write(f"**Valid rows:** {row_count:,}")
st.sidebar.write(f"**House power limit:** {limit:,.0f} W")
st.sidebar.write(f"**Humid rooms:** {', '.join(sorted(humid)) if humid else 'None'}")

all_violations = violations(house)
total_watts = sum(d.get("watts", 0) for d in house["devices"].values())
device_count = len(house["devices"])
room_count = len(house["rooms"])
hub_count = len(house["hubs"])


# ------------------------- DASHBOARD -------------------------

if page == "Dashboard":
    st.markdown('<div class="main-title">Smart Home Dashboard</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-title">Monitor your smart home devices, connectivity, safety and power limits.</div>', unsafe_allow_html=True)
    st.write("")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Devices", device_count)
    c2.metric("Rooms", room_count)
    c3.metric("Hubs", hub_count)
    c4.metric("Power Consumption", f"{total_watts:,.0f} W")

    st.write("")
    left, right = st.columns([1.15, 1])
    with left:
        st.subheader("System consistency")
        if all_violations:
            st.error(f"{len(all_violations)} rule violation(s) detected.")
            summary = {}
            for rule, message in all_violations:
                summary[rule] = summary.get(rule, 0) + 1
            st.dataframe(
                pd.DataFrame([
                    {"Rule": r, "Description": RULES.get(r, ""), "Occurrences": count}
                    for r, count in sorted(summary.items())
                ]),
                use_container_width=True,
                hide_index=True
            )
        else:
            st.success("The house is consistent. No rules are violated.")

    with right:
        st.subheader("House power usage")
        usage_pct = (total_watts / limit * 100) if limit else 0
        st.metric("House limit", f"{limit:,.0f} W", f"{usage_pct:.1f}% used")
        st.progress(min(max(usage_pct / 100, 0.0), 1.0))
        st.caption(f"Remaining capacity: {max(limit - total_watts, 0):,.0f} W")

    st.divider()
    st.subheader("Power consumption by room")
    room_power = []
    for room, info in house["rooms"].items():
        used = sum(d.get("watts", 0) for d in house["devices"].values() if d.get("room") == room)
        room_power.append({
            "Room": room,
            "Power Used (W)": used,
            "Power Limit (W)": info["limit"]
        })
    room_df = pd.DataFrame(room_power)
    chart_col, table_col = st.columns([1.2, 1])
    with chart_col:
        st.bar_chart(room_df.set_index("Room")[["Power Used (W)", "Power Limit (W)"]])
    with table_col:
        st.dataframe(room_df, use_container_width=True, hide_index=True)

    st.caption("Dataset-derived values are used when a valid energy dataset is available. Otherwise, default values are applied.")


# ------------------------- DEVICES ---------------------------

elif page == "Devices":
    st.markdown('<div class="main-title">Device Inventory</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-title">View registered devices and their properties.</div>', unsafe_allow_html=True)

    device_rows = []
    for name, d in house["devices"].items():
        device_rows.append({
            "Device": name,
            "Class": ", ".join(d.get("types", [])),
            "Room": d.get("room", "—"),
            "Protocol": ", ".join(d.get("protocols", [])),
            "Hub": d.get("hub", "No hub"),
            "Power (W)": d.get("watts", 0),
            "Waterproof": "Yes" if d.get("waterproof") else "No",
            "Plug": d.get("plug", "—")
        })
    df = pd.DataFrame(device_rows)
    search = st.text_input("Search devices", placeholder="Enter device name, class, room or protocol")
    if search:
        mask = df.astype(str).apply(lambda col: col.str.contains(search, case=False, na=False)).any(axis=1)
        df = df[mask]
    st.dataframe(df, use_container_width=True, hide_index=True)

    st.subheader("Device details")
    selected = st.selectbox("Select a device", list(house["devices"].keys()))
    selected_device = house["devices"][selected]
    st.json(selected_device)

    st.divider()
    st.subheader("Add a device to the current session")
    st.caption("This adds a device to the in-app house model. It does not modify your original Python source.")
    with st.form("add_device_form"):
        new_name = st.text_input("Device ID", placeholder="e.g. smartlight2")
        type_options = list(SUB.keys())
        new_type = st.selectbox("Device class", type_options + ["Toaster"])
        new_room = st.selectbox("Room", list(house["rooms"].keys()))
        new_protocol = st.selectbox("Protocol", ["WiFi", "Zigbee", "ZWave", "Bluetooth"])
        hub_options = ["No hub"] + list(house["hubs"].keys())
        new_hub = st.selectbox("Hub", hub_options)
        new_watts = st.number_input("Power (watts)", min_value=0, max_value=100000, value=10, step=1)
        waterproof = st.checkbox("Waterproof", value=True)
        outdoor = st.checkbox("Outdoor-only device", value=False)
        submitted = st.form_submit_button("Add device", use_container_width=True)

    if submitted:
        if not new_name.strip():
            st.warning("Please enter a device ID.")
        elif new_name in house["devices"]:
            st.warning("A device with this ID already exists.")
        else:
            new_device = {
                "types": [new_type],
                "protocols": [new_protocol],
                "room": new_room,
                "watts": new_watts,
                "waterproof": waterproof
            }
            if new_hub != "No hub":
                new_device["hub"] = new_hub
            if outdoor:
                new_device["outdoor_only"] = True
            st.session_state.extra_devices[new_name.strip()] = new_device
            st.success(f"{new_name} added. Select another page or rerun to see updated results.")
            st.rerun()


# ------------------------- ROOMS & HUBS ----------------------

elif page == "Rooms & Hubs":
    st.markdown('<div class="main-title">Rooms & Hubs</div>', unsafe_allow_html=True)
    st.subheader("Room information")
    room_rows = []
    for room, info in house["rooms"].items():
        devices = [d for d in house["devices"].values() if d.get("room") == room]
        used = sum(d.get("watts", 0) for d in devices)
        room_rows.append({
            "Room": room,
            "Devices": len(devices),
            "Power Used (W)": used,
            "Power Limit (W)": info["limit"],
            "Status": "Over limit" if used > info["limit"] else "Within limit",
            "Humid": "Yes" if room in house["humid"] else "No"
        })
    st.dataframe(pd.DataFrame(room_rows), use_container_width=True, hide_index=True)

    st.subheader("Hub information")
    hub_rows = []
    for hub, info in house["hubs"].items():
        connected = [n for n, d in house["devices"].items() if d.get("hub") == hub]
        hub_rows.append({
            "Hub": hub,
            "Room": info["room"],
            "Supported Protocols": ", ".join(info["protocols"]),
            "Connected Devices": len(connected),
            "Maximum Capacity": info["max"],
            "Status": "Over capacity" if len(connected) > info["max"] else "Within capacity"
        })
    st.dataframe(pd.DataFrame(hub_rows), use_container_width=True, hide_index=True)

    st.subheader("Hub connections")
    for hub, info in house["hubs"].items():
        connected = [n for n, d in house["devices"].items() if d.get("hub") == hub]
        with st.expander(f"{hub} — {info['room']} ({len(connected)}/{info['max']} devices)"):
            st.write("**Protocols:**", ", ".join(info["protocols"]))
            st.write("**Connected devices:**", ", ".join(connected) if connected else "None")


# ------------------------- COMPATIBILITY ---------------------

elif page == "Compatibility Checker":
    st.markdown('<div class="main-title">Compatibility Checker</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-title">Create a temporary device configuration and evaluate it against the knowledge-base rules.</div>', unsafe_allow_html=True)

    with st.form("compatibility_form"):
        col1, col2 = st.columns(2)
        with col1:
            dev_name = st.text_input("Device ID", value="test_device")
            dev_type = st.selectbox("Device class", [
                "SmartLight", "Thermostat", "Camera", "Sensor",
                "SmartPlug", "Appliance", "HeavyAppliance", "Toaster"
            ])
            dev_room = st.selectbox("Room", list(house["rooms"].keys()) + ["Attic"])
            dev_protocol = st.selectbox("Communication protocol", ["WiFi", "Zigbee", "ZWave", "Bluetooth"])
            dev_hub = st.selectbox("Connected hub", ["No hub"] + list(house["hubs"].keys()))
        with col2:
            dev_watts = st.number_input("Power consumption (W)", min_value=0, max_value=100000, value=10, step=1)
            dev_waterproof = st.checkbox("Waterproof device", value=True)
            dev_outdoor = st.checkbox("Outdoor-only device", value=False)
            dev_plug = st.selectbox("Smart plug for heavy appliance", ["None"] + list(house["devices"].keys()))
        run_check = st.form_submit_button("Check compatibility", use_container_width=True)

    if run_check:
        if not dev_name.strip():
            st.warning("Enter a device ID.")
        elif dev_name in house["devices"]:
            st.warning("That device ID already exists in the house.")
        else:
            test_house = copy.deepcopy(house)
            test_device = {
                "types": [dev_type],
                "protocols": [dev_protocol],
                "room": dev_room,
                "watts": dev_watts,
                "waterproof": dev_waterproof
            }
            if dev_hub != "No hub":
                test_device["hub"] = dev_hub
            if dev_outdoor:
                test_device["outdoor_only"] = True
            if dev_plug != "None":
                test_device["plug"] = dev_plug
            test_house["devices"][dev_name.strip()] = test_device

            result = violations(test_house)
            new_device_issues = [
                (r, msg) for r, msg in result
                if msg.startswith(f"{dev_name.strip()}:")
            ]
            # Also include house/room/hub-wide issues caused by adding this device.
            if not new_device_issues:
                new_device_issues = result

            st.divider()
            if result:
                st.error(f"Configuration is inconsistent: {len(result)} total violation(s) found in the house.")
                st.warning("The report below includes all violations after adding the temporary device.")
                for rule, message in result:
                    st.markdown(f"- **{rule} — {RULES.get(rule, 'Unknown rule')}**  \n  {message}")
            else:
                st.success("Compatible! No consistency rules were violated.")
            if dev_hub != "No hub" and dev_protocol:
                if dev_protocol in house["hubs"][dev_hub]["protocols"]:
                    if dev_protocol != "Bluetooth" or house["hubs"][dev_hub]["room"] == dev_room:
                        st.info("Hub protocol and room compatibility: supported.")
                    else:
                        st.warning("Bluetooth requires the hub and device to be in the same room.")
                else:
                    st.warning("The selected hub does not support this protocol.")


# ------------------------- CONSISTENCY TESTS -----------------

elif page == "Consistency Tests":
    st.markdown('<div class="main-title">Consistency Test Suite</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-title">Run the 18 predefined test cases against the current house model.</div>', unsafe_allow_html=True)

    if st.button("Run all 18 tests", type="primary", use_container_width=True):
        results = []
        passed = 0
        for name, change, expected in TESTS:
            O = faulty(change, house)
            found_rules = {r for r, message in violations(O)}
            ok = (expected is None and not found_rules) or (expected is not None and expected in found_rules)
            if ok:
                passed += 1
            results.append({
                "Test Case": name,
                "Expected Rule": expected if expected else "No violation",
                "Detected Rules": ", ".join(sorted(found_rules)) if found_rules else "Consistent",
                "Result": "PASS" if ok else "FAIL"
            })
        st.session_state.test_results = results
        st.session_state.test_score = passed

    if "test_results" in st.session_state:
        passed = st.session_state.test_score
        total = len(st.session_state.test_results)
        a, b, c = st.columns(3)
        a.metric("Tests Passed", f"{passed}/{total}")
        b.metric("Tests Failed", total - passed)
        c.metric("Success Rate", f"{passed / total * 100:.1f}%")
        if passed == total:
            st.success("All test cases passed.")
        else:
            st.warning("Some test cases need attention.")
        results_df = pd.DataFrame(st.session_state.test_results)
        st.dataframe(
            results_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Result": st.column_config.TextColumn("Result")
            }
        )
        csv_data = results_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            "Download test report (CSV)",
            data=csv_data,
            file_name="smart_home_test_report.csv",
            mime="text/csv",
            use_container_width=True
        )
    else:
        st.info("Click **Run all 18 tests** to generate the test report.")


# ------------------------- RULES -----------------------------

elif page == "Rules (R1–R18)":
    st.markdown('<div class="main-title">Knowledge Base Rules</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-title">The 18 constraints used by the Smart Home Device Compatibility Reasoner.</div>', unsafe_allow_html=True)

    filter_text = st.text_input("Search rules", placeholder="Search by rule ID or description")
    for rule_id, description in RULES.items():
        if filter_text and filter_text.lower() not in (rule_id + " " + description).lower():
            continue
        with st.expander(f"{rule_id} — {description}"):
            if rule_id in {f"R{i}" for i in range(1, 6)}:
                category = "Connectivity"
            elif rule_id in {f"R{i}" for i in range(6, 12)}:
                category = "Safety and device restrictions"
            else:
                category = "Power, cardinality and structure"
            st.write(f"**Category:** {category}")
            matching = [message for r, message in all_violations if r == rule_id]
            if matching:
                st.error(f"Currently violated ({len(matching)} occurrence(s))")
                for message in matching:
                    st.write(f"- {message}")
            else:
                st.success("No current violation for this rule.")


# ------------------------- FOOTER -----------------------------

st.sidebar.divider()
st.sidebar.caption("Smart Home Device Compatibility Reasoner")
st.sidebar.caption("Ontology • Connectivity • Safety • Power • Testing")
