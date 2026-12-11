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
    cols = {
        "RH_1": "Kitchen", "RH_2": "LivingRoom",
        "RH_3": "Laundry", "RH_5": "Bathroom",
        "RH_9": "Bedroom"
    }

    try:
        if uploaded_file is not None:
            uploaded_file.seek(0)
            reader = csv.DictReader(
                line.decode("utf-8") if isinstance(line, bytes) else line
                for line in uploaded_file
            )
            source = uploaded_file.name
        elif os.path.exists(path):
            file = open(path, newline="", encoding="utf-8")
            reader = csv.DictReader(file)
            source = path
        else:
            return 5000, set(WET_ROOMS), "Default values (CSV not found)", 0

        peak = 0.0
        sums = dict.fromkeys(cols, 0.0)
        n = 0

        for row in reader:
            try:
                peak = max(peak, float(row["Appliances"]))
                for c in cols:
                    sums[c] += float(row[c])
                n += 1
            except (KeyError, TypeError, ValueError):
                continue

        if 'file' in locals():
            file.close()

        if n == 0:
            return 5000, set(WET_ROOMS), "Default values (no valid rows)", 0

        humid = {
            cols[c] for c in cols
            if sums[c] / n > humid_limit
        }
        return peak * 6, humid, source, n