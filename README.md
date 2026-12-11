Smart Home Device Compatibility Reasoner
An ontology-based Smart Home Device Compatibility Reasoner built with Python and Streamlit. The application models a smart home environment and checks whether devices satisfy class, connectivity, safety, power-consumption, and cardinality constraints.
Features
- Dashboard: View device, room, hub, and power-consumption summaries.
- Device Inventory: Browse registered devices and inspect their properties.
- Add Devices: Add devices to the current application session.
- Rooms & Hubs: Review room power limits, hub protocols, and hub capacity.
- Compatibility Checker: Test a proposed device configuration against the knowledge base.
- Consistency Tests: Run 18 predefined test cases and download the test report as CSV.
- Rule Explanations: Explore all 18 constraints (R1–R18) and see current violations.
- Dataset Integration: Optionally use energydata_complete.csv to derive the house power limit and humid-room information.
Project Structure
smart-home-device-compatibility-reasoner/
├── app.py
├── requirements.txt
├── README.md
└── energydata_complete.csv   # Optional dataset
Requirements
- Python 3.9 or later
- pip
- The packages listed in requirements.txt
Installation
1. Clone this repository:
   git clone https://github.com/YOUR-USERNAME/smart-home-device-compatibility-reasoner.git
2. Open the project directory:
   cd smart-home-device-compatibility-reasoner
3. (Optional) Create and activate a virtual environment:
   Windows
   python -m venv venv
   venv\Scripts\activate
   macOS / Linux
   python3 -m venv venv
   source venv/bin/activate
4. Install dependencies:
   pip install -r requirements.txt
Run the Application
Start the Streamlit application:
streamlit run app.py
Streamlit will provide a local URL, usually http://localhost:8501, where the application can be opened in your browser.
Dataset
The application optionally uses energydata_complete.csv.
- Place the CSV file in the same directory as app.py, or upload it using the sidebar file uploader.
- The dataset should contain these columns:
  - Appliances
  - RH_1
  - RH_2
  - RH_3
  - RH_5
  - RH_9
- If the dataset is not available or contains no valid rows, the application uses its built-in default values.
The dataset is optional; the application can run without it.
Knowledge Base
The reasoner uses a class hierarchy and 18 consistency rules.
Rule	Description
R1	Device must have exactly one protocol
R2	Device must be in a valid room
R3	Zigbee, Z-Wave, and Bluetooth devices need a hub
R4	Hub must support the device protocol
R5	Bluetooth hub must be in the same room
R6	Disjoint classes cannot be combined
R7	Camera is not allowed in the bathroom
R8	Outdoor device must be in the garden
R9	Non-waterproof device is not allowed in wet or humid rooms
R10	Heavy appliance needs a sufficiently strong smart plug
R11	Plug must be a SmartPlug
R12	Room power limit must not be exceeded
R13	House power limit must not be exceeded
R14	Hub capacity must not be exceeded
R15	Only one thermostat is allowed per room
R16	Thermostat requires a sensor in the same room
R17	Device must have a known class
R18	Hub must be in a valid room


Notes and Limitations
- The application is a rule-based/ontology-inspired reasoner; it does not train a machine-learning model.
- Devices added through the interface are stored in Streamlit session state and are not permanently saved to a database.
- The predefined test suite checks whether each expected rule is detected. A test may also trigger additional rules.
- The CSV dataset is used to derive configuration values; it is not used to train an AI model.
Technologies
- Python
- Streamlit
- Pandas
- CSV data processing
License
No license has been specified. Add a license if you intend to allow others to reuse, modify, or distribute this project.
