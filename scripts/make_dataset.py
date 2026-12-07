"""Génère le jeu de données FICTIF de ReqPilot : exigences ADAS, cas de test, anomalies et annotations.

Programme fictif « NovaDrive » : quatre fonctions d'aide à la conduite (AEB, ACC, LKA, BSD), plus
l'IHM et le diagnostic. Les exigences contiennent des défauts VOLONTAIRES, annotés à la main, pour
mesurer ce que l'outil détecte et ce qu'il rate. Les niveaux ASIL sont plausibles mais inventés :
ils ne proviennent d'aucune analyse de risques réelle.

Trois jeux, comme dans un vrai projet d'apprentissage :
- « dev »        : sert à écrire et régler les règles, le glossaire, les seuils et les prompts ;
- « validation » : autres tournures ; sert à analyser les erreurs et à choisir les améliorations
  (v0.1 l'appelait « held-out » : une fois utilisé pour corriger l'outil, il ne mesure plus
  honnêtement la généralisation) ;
- « test »       : écrit AVANT les améliorations de la v0.2 et jamais utilisé pour régler quoi que
  ce soit. C'est le seul chiffre de généralisation à citer.

    python scripts/make_dataset.py   ->  data/*.json
"""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data"

# (id, niveau, fonction, ASIL, parents, texte, défauts annotés)
DEV_REQS = [
    # --- AEB : freinage d'urgence automatique ---
    ("SYS-AEB-001", "SYS", "AEB", "D", [], "When a collision with a vehicle ahead is predicted with a time-to-collision (TTC) below 1.5 s, the AEB system shall apply the brakes with a deceleration of at least 6 m/s².", []),
    ("SYS-AEB-002", "SYS", "AEB", "D", [], "When a pedestrian is detected in the vehicle path at a distance below 15 m and the vehicle speed is between 10 km/h and 60 km/h, the AEB system shall trigger emergency braking within 200 ms.", []),
    ("SYS-AEB-003", "SYS", "AEB", "B", [], "The AEB system shall warn the driver quickly before an emergency braking.", ["VAGUE"]),
    ("SYS-AEB-004", "SYS", "AEB", "B", [], "If the front radar reports a failure, then the AEB system shall inform the driver with a warning on the instrument cluster within 1 s.", []),
    ("SYS-AEB-005", "SYS", "AEB", "D", [], "The AEB system shall avoid false braking as far as possible.", ["ESCAPE"]),
    ("SYS-AEB-006", "SYS", "AEB", "D", [], "When a pedestrian is detected in the vehicle path at a distance below 15 m, the AEB system shall trigger emergency braking within 500 ms.", []),
    ("SYS-AEB-007", "SYS", "AEB", "QM", [], "The driver shall be able to deactivate the AEB function in the vehicle settings menu, and the AEB function shall be reactivated at each ignition cycle.", ["COMPOUND"]),
    ("SYS-AEB-008", "SYS", "AEB", "D", [], "The AEB system should detect stationary vehicles at a distance of 80.", ["WEAK_MODAL", "MISSING_UNIT"]),
    ("SYS-AEB-009", "SYS", "AEB", "D", [], "While the vehicle speed is below 5 km/h, the AEB system shall not trigger emergency braking.", []),
    ("SW-AEB-101", "SW", "AEB", "D", ["SYS-AEB-001"], "The braking request module shall send a deceleration request of 6 m/s² to the brake controller within 50 ms after the TTC falls below 1.5 s.", []),
    ("SW-AEB-102", "SW", "AEB", "D", ["SYS-AEB-002"], "The perception module shall classify pedestrians with a recall of at least 95 % on the validation dataset.", []),
    ("SW-AEB-103", "SW", "AEB", "B", [], "The AEB software shall log all relevant events, etc.", ["VAGUE", "OPEN_ENDED"]),
    ("SW-AEB-104", "SW", "AEB", "B", ["SYS-AEB-004"], "It shall send the failure status to the instrument cluster every 100 ms.", ["PRONOUN"]),
    ("SW-AEB-105", "SW", "AEB", "B", ["SYS-AEB-001"], "The brake controller interface shall acknowledge each deceleration request within 20 ms.", []),
    ("SW-AEB-106", "SW", "AEB", "D", ["SYS-AEB-002"], "The fusion module shall associate camera and radar objects within 30 ms of their reception.", []),
    # --- ACC : régulateur de vitesse adaptatif ---
    ("SYS-ACC-001", "SYS", "ACC", "B", [], "While ACC is active, the ACC system shall maintain the time gap to the preceding vehicle selected by the driver between 1.0 s and 2.5 s.", []),
    ("SYS-ACC-002", "SYS", "ACC", "B", [], "While ACC is active, the ACC system shall limit the vehicle acceleration to 2.0 m/s² and the deceleration to 3.5 m/s².", ["COMPOUND"]),
    ("SYS-ACC-003", "SYS", "ACC", "QM", [], "The ACC system shall provide a comfortable and smooth driving experience.", ["VAGUE"]),
    ("SYS-ACC-004", "SYS", "ACC", "C", [], "When the driver presses the brake pedal, the ACC system shall deactivate within 100 ms.", []),
    ("SYS-ACC-005", "SYS", "ACC", "B", [], "The ACC system shall be available at vehicle speeds between 30 and 160 km/h.", []),
    ("SYS-ACC-006", "SYS", "ACC", "B", [], "When the preceding vehicle stops, the ACC system shall stop the vehicle at a distance of at least 3 m behind it, if possible.", ["ESCAPE"]),
    ("SYS-ACC-007", "SYS", "ACC", "B", [], "While ACC is active, the ACC system shall maintain the time gap to the preceding vehicle between 0.8 s and 2.5 s.", []),
    ("SW-ACC-201", "SW", "ACC", "B", ["SYS-ACC-001"], "The longitudinal controller shall compute the target speed every 20 ms.", []),
    ("SW-ACC-202", "SW", "ACC", "C", ["SYS-ACC-004"], "The ACC state machine shall switch from ACTIVE to STANDBY when the brake pedal signal is received.", []),
    ("SW-ACC-203", "SW", "ACC", "B", ["SYS-ACC-099"], "The radar driver shall provide object lists at 20 Hz.", []),
    ("SW-ACC-204", "SW", "ACC", "B", ["SYS-ACC-002"], "The ACC software will saturate the acceleration request to the limits defined in the calibration.", ["WEAK_MODAL"]),
    ("SW-ACC-205", "SW", "ACC", "B", ["SYS-ACC-005"], "The ACC software shall reject an activation request when the vehicle speed is below 30 km/h or above 160 km/h.", []),
    # --- LKA : aide au maintien dans la voie ---
    ("SYS-LKA-001", "SYS", "LKA", "C", [], "When the vehicle crosses a lane marking without the turn indicator activated and the vehicle speed is above 60 km/h, the LKA system shall apply a corrective steering torque of at most 3 Nm.", []),
    ("SYS-LKA-002", "SYS", "LKA", "B", [], "The LKA system shall detect lane markings in all weather conditions.", ["VAGUE"]),
    ("SYS-LKA-003", "SYS", "LKA", "C", [], "If the driver applies a steering torque above 2.5 Nm, then the LKA system shall hand back control to the driver within 100 ms.", []),
    ("SYS-LKA-004", "SYS", "LKA", "QM", [], "The LKA system shall display its status to the driver and shall emit an acoustic warning when it becomes unavailable.", ["COMPOUND"]),
    ("SYS-LKA-005", "SYS", "LKA", "C", [], "When the vehicle drifts over a lane marking with no turn indicator and a speed above 60 km/h, the LKA system shall apply a corrective steering torque of at most 3 Nm.", []),
    ("SYS-LKA-006", "SYS", "LKA", "QM", [], "Where the vehicle is equipped with a front camera, the LKA system shall be available after the driver activates it in the settings menu.", []),
    ("SW-LKA-301", "SW", "LKA", "C", ["SYS-LKA-001"], "The lane detection module shall estimate the lateral offset to the lane marking with an accuracy of 0.1.", ["MISSING_UNIT"]),
    ("SW-LKA-302", "SW", "LKA", "C", ["SYS-LKA-003"], "The torque monitoring function shall sample the steering torque sensor every 10 ms.", []),
    ("SW-LKA-303", "SW", "LKA", "C", ["SYS-LKA-001"], "The steering request shall be limited to 3 Nm by the torque limiter.", []),
    # --- BSD : détection d'angle mort ---
    ("SYS-BSD-001", "SYS", "BSD", "A", [], "When a vehicle is present in the blind spot zone and the turn indicator is activated on the same side, the BSD system shall flash the side mirror warning light at 2 Hz.", []),
    ("SYS-BSD-002", "SYS", "BSD", "A", [], "The BSD system shall detect vehicles in the blind spot zone at an adequate range.", ["VAGUE"]),
    ("SYS-BSD-003", "SYS", "BSD", "A", [], "The BSD system must indicate a degraded mode if the rear radars are blocked.", ["WEAK_MODAL"]),
    ("SYS-BSD-004", "SYS", "BSD", "A", [], "The BSD system shall warn for vehicles, motorcycles, bicycles and so on.", ["OPEN_ENDED"]),
    ("SW-BSD-401", "SW", "BSD", "A", ["SYS-BSD-001"], "The warning manager shall activate the mirror light output within 150 ms after the turn indicator is activated.", []),
    ("SW-BSD-402", "SW", "BSD", "A", ["SYS-BSD-002"], "This function shall discard radar targets with a confidence below 0.7.", ["PRONOUN"]),
    ("SW-BSD-403", "SW", "BSD", "A", ["SYS-BSD-003"], "The radar blockage detector shall report a blockage when the mean signal power stays below -90 dBm for 5 s.", []),
    # --- IHM et diagnostic ---
    ("SYS-HMI-001", "SYS", "HMI", "QM", [], "The ADAS HMI shall display ADAS warnings in a user-friendly way.", ["VAGUE"]),
    ("SYS-HMI-002", "SYS", "HMI", "B", [], "When an ADAS function becomes unavailable, the ADAS HMI shall display an unavailability message within 500 ms.", []),
    ("SYS-DIAG-001", "SYS", "DIAG", "B", [], "When a sensor failure is detected, the ADAS ECU shall store a diagnostic trouble code within 1 s.", []),
    ("SYS-DIAG-002", "SYS", "DIAG", "QM", [], "The ADAS ECU shall be ready to operate in less than 300 after power-up.", ["MISSING_UNIT"]),
]

# Conflits et doublons entre exigences (paires annotées)
# (SYS-AEB-006, SYS-AEB-009) ajouté en v0.2 : à 3 km/h avec un piéton à 10 m, SYS-AEB-006 impose de
# freiner et SYS-AEB-009 l'interdit. Conflit réel, manqué par l'annotation initiale et révélé par la
# détection des conflits logiques (shall / shall not).
DEV_CONFLICTS = [("SYS-AEB-002", "SYS-AEB-006"), ("SYS-ACC-001", "SYS-ACC-007"), ("SYS-AEB-006", "SYS-AEB-009")]
DEV_DUPLICATES = [("SYS-LKA-001", "SYS-LKA-005")]

# Cas de test (une exigence peut ne pas en avoir : c'est un défaut de couverture)
DEV_TESTS = {
    "TC-001": ["SYS-AEB-001", "SW-AEB-101"], "TC-002": ["SYS-AEB-002", "SW-AEB-106"], "TC-003": ["SYS-AEB-003"],
    "TC-004": ["SYS-AEB-004", "SW-AEB-104"], "TC-005": ["SYS-AEB-005"], "TC-006": ["SYS-AEB-006"],
    "TC-007": ["SYS-AEB-007"], "TC-008": ["SYS-AEB-008"], "TC-009": ["SYS-AEB-009"], "TC-010": ["SW-AEB-102"],
    "TC-011": ["SW-AEB-105"], "TC-020": ["SYS-ACC-001", "SW-ACC-201"], "TC-021": ["SYS-ACC-002", "SW-ACC-204"],
    "TC-022": ["SYS-ACC-003"], "TC-023": ["SYS-ACC-004", "SW-ACC-202"], "TC-024": ["SYS-ACC-005", "SW-ACC-205"],
    "TC-025": ["SYS-ACC-006"], "TC-026": ["SYS-ACC-007"], "TC-027": ["SW-ACC-203"], "TC-030": ["SYS-LKA-001", "SW-LKA-303"],
    "TC-031": ["SYS-LKA-002", "SW-LKA-301"], "TC-032": ["SYS-LKA-003"], "TC-033": ["SYS-LKA-004"], "TC-034": ["SYS-LKA-005"],
    "TC-035": ["SYS-LKA-006"], "TC-040": ["SYS-BSD-001", "SW-BSD-401"], "TC-041": ["SYS-BSD-002", "SW-BSD-402"],
    "TC-042": ["SYS-BSD-003", "SW-BSD-403"], "TC-043": ["SYS-BSD-004"], "TC-050": ["SYS-HMI-001"], "TC-051": ["SYS-DIAG-001"],
}
# Non couvertes volontairement : SW-AEB-103, SW-LKA-302, SYS-HMI-002, SYS-DIAG-002

# (id, titre, description, exigences liées, doublon de, pertinent pour la sécurité)
DEV_ISSUES = [
    ("ISS-001", "AEB did not brake for stopped car at 50 km/h", "During test drive TD-12 the ego vehicle approached a stationary car at 50 km/h. The TTC went below 1.5 s but no braking request was sent to the brake controller.", ["SYS-AEB-001", "SW-AEB-101"], None, True),
    ("ISS-002", "No emergency braking on stationary vehicle", "Stationary target, ego speed 48 km/h: the deceleration request is missing although the computed TTC is under 1.5 s.", ["SYS-AEB-001", "SW-AEB-101"], "ISS-001", True),
    ("ISS-003", "Pedestrian braking triggered too late", "Pedestrian dummy at 12 m in the path, ego speed 30 km/h. Emergency braking started 420 ms after the pedestrian detection.", ["SYS-AEB-002", "SYS-AEB-006"], None, True),
    ("ISS-004", "False braking under highway bridge", "Unexpected emergency braking at 110 km/h when passing under a bridge. Radar reflection on the bridge structure is suspected.", ["SYS-AEB-005"], None, True),
    ("ISS-005", "Radar failure warning not displayed", "Front radar unplugged on the bench: no warning appears on the instrument cluster, the failure status message is not received.", ["SYS-AEB-004", "SW-AEB-104"], None, False),
    ("ISS-006", "ACC time gap below 1 s", "With ACC active and the shortest gap setting, the measured time gap to the preceding vehicle was 0.85 s.", ["SYS-ACC-001", "SYS-ACC-007"], None, False),
    ("ISS-007", "ACC does not deactivate on brake pedal", "Driver pressed the brake pedal: ACC stayed active for 400 ms and kept accelerating.", ["SYS-ACC-004", "SW-ACC-202"], None, True),
    ("ISS-008", "ACC remains engaged after driver braking", "After a brake pedal press the ACC state machine stays in ACTIVE instead of switching to STANDBY.", ["SYS-ACC-004", "SW-ACC-202"], "ISS-007", True),
    ("ISS-009", "Harsh acceleration with ACC", "Passengers report a jerky start: longitudinal acceleration peak of 2.6 m/s² recorded with ACC active.", ["SYS-ACC-002", "SW-ACC-204"], None, False),
    ("ISS-010", "LKA corrective torque too strong", "Lane departure test at 80 km/h: the corrective steering torque reached 4.2 Nm.", ["SYS-LKA-001", "SW-LKA-303"], None, True),
    ("ISS-011", "LKA does not hand back control to driver", "Driver applied 3 Nm on the steering wheel, LKA kept steering for 600 ms before releasing.", ["SYS-LKA-003", "SW-LKA-302"], None, True),
    ("ISS-012", "Lane markings lost at night in rain", "Night drive in heavy rain: lane markings not detected for 40 % of the route.", ["SYS-LKA-002"], None, False),
    ("ISS-013", "Blind spot light flashes at wrong frequency", "Mirror warning light flashes at 1 Hz instead of 2 Hz when the turn indicator is on with a car in the blind spot.", ["SYS-BSD-001", "SW-BSD-401"], None, False),
    ("ISS-014", "No blind spot warning for motorcycle", "A motorcycle stayed in the left blind spot zone for 3 s without any warning.", ["SYS-BSD-002", "SYS-BSD-004"], None, False),
    ("ISS-015", "Blocked rear radar not reported", "Rear bumper covered with mud: no degraded mode indication was shown to the driver.", ["SYS-BSD-003", "SW-BSD-403"], None, False),
    ("ISS-016", "Unavailability message displayed late", "LKA became unavailable after camera blindness, the HMI message appeared after 1.2 s.", ["SYS-HMI-002"], None, False),
    ("ISS-017", "No DTC stored after camera disconnection", "Front camera disconnected during operation: no diagnostic trouble code found in memory.", ["SYS-DIAG-001"], None, False),
    ("ISS-018", "ADAS ECU slow to start", "The ADAS ECU becomes ready 450 ms after power-up.", ["SYS-DIAG-002"], None, False),
    ("ISS-019", "Blind spot mirror LED blinking slowly", "The blind spot indicator LED in the mirror blinks too slowly, about once per second.", ["SYS-BSD-001", "SW-BSD-401"], "ISS-013", False),
    ("ISS-020", "AEB triggered at 3 km/h in car park", "Emergency braking triggered at 3 km/h while parking near a wall.", ["SYS-AEB-009"], None, True),
    ("ISS-021", "Child pedestrian classified as unknown object", "Child dummy crossing the road was classified as an unknown object by the perception module.", ["SW-AEB-102", "SYS-AEB-002"], None, True),
    ("ISS-022", "Camera radar fusion latency over budget", "Object association between camera and radar takes 55 ms in dense traffic.", ["SW-AEB-106"], None, True),
    ("ISS-023", "ACC activation accepted at 20 km/h", "ACC could be activated at 20 km/h on a city road.", ["SYS-ACC-005", "SW-ACC-205"], None, False),
    ("ISS-024", "Radar object list rate drops to 10 Hz", "The radar driver publishes object lists at 10 Hz under high CPU load.", ["SW-ACC-203"], None, False),
    ("ISS-025", "LKA available without activation in settings", "LKA intervened although the driver never activated it in the settings menu.", ["SYS-LKA-006"], None, False),
    ("ISS-026", "Lateral offset error of 0.3 m", "The lane detection module estimates the lateral offset with a 0.3 m error on worn markings.", ["SW-LKA-301"], None, True),
    ("ISS-027", "Brake controller acknowledgement too slow", "Deceleration requests are acknowledged by the brake controller interface after 35 ms.", ["SW-AEB-105"], None, True),
    ("ISS-028", "Phantom braking on motorway overpass", "Sudden braking with no obstacle when driving under an overpass on the motorway.", ["SYS-AEB-005"], "ISS-004", True),
    ("ISS-029", "No driver warning before AEB intervention", "AEB braked without any prior visual or acoustic warning to the driver.", ["SYS-AEB-003"], None, False),
    ("ISS-030", "AEB cannot be switched off in settings", "The AEB on/off entry is missing in the vehicle settings menu.", ["SYS-AEB-007"], None, False),
]

# --- Jeu de validation (« held-out » en v0.1) : écrit après les règles, autres tournures ---
HO_REQS = [
    ("SYS-AEB-020", "SYS", "AEB", "D", [], "When the ego vehicle approaches a cyclist crossing its path with a TTC below 1.2 s, the AEB system shall brake with a deceleration of at least 5 m/s².", []),
    ("SYS-AEB-021", "SYS", "AEB", "B", [], "The AEB system shall respond promptly to a driver override.", ["VAGUE"]),
    ("SYS-AEB-022", "SYS", "AEB", "D", [], "The AEB system shall detect obstacles under normal visibility, when applicable.", ["VAGUE", "ESCAPE"]),
    ("SW-AEB-120", "SW", "AEB", "D", ["SYS-AEB-020"], "The perception module shall track cyclists at a range of 60.", ["MISSING_UNIT"]),
    ("SW-AEB-121", "SW", "AEB", "D", ["SYS-AEB-020"], "They shall be prioritised by the threat assessment over static objects.", ["PRONOUN"]),
    ("SYS-ACC-020", "SYS", "ACC", "B", [], "When a vehicle cuts in at a distance below 20 m, the ACC system shall reduce the speed and shall alert the driver.", ["COMPOUND"]),
    ("SYS-ACC-021", "SYS", "ACC", "B", [], "The ACC system could resume automatically after a stop of less than 3 s.", ["WEAK_MODAL"]),
    ("SYS-ACC-022", "SYS", "ACC", "B", [], "While the ACC is engaged, the ACC system shall keep the set speed with an error below 2 km/h.", []),
    ("SW-ACC-220", "SW", "ACC", "B", [], "The speed controller shall support trucks, buses, vans, among others.", ["OPEN_ENDED"]),
    ("SYS-LKA-020", "SYS", "LKA", "C", [], "If the camera is blinded by the sun, then the LKA system shall become unavailable within 200 ms.", []),
    ("SYS-LKA-021", "SYS", "LKA", "QM", [], "The LKA system shall provide an intuitive haptic feedback.", ["VAGUE"]),
    ("SW-LKA-320", "SW", "LKA", "C", ["SYS-LKA-020"], "The camera monitor shall evaluate the image contrast every 50 ms.", []),
    ("SYS-BSD-020", "SYS", "BSD", "A", [], "When a vehicle approaches from behind at more than 10 km/h relative speed, the BSD system shall warn the driver 3 s before it enters the blind spot.", []),
    ("SYS-BSD-021", "SYS", "BSD", "A", [], "The BSD system shall have sufficient coverage of the adjacent lane.", ["VAGUE"]),
    ("SYS-HMI-020", "SYS", "HMI", "QM", [], "The ADAS HMI shall show the speed limit and the ACC set speed.", []),
    ("SYS-DIAG-020", "SYS", "DIAG", "B", [], "When the supply voltage drops below 9 V, the ADAS ECU shall switch to a safe state within 10 ms.", []),
    # Défauts sans mot-clé : invisibles pour une liste de termes, ils demandent de comprendre le sens
    ("SYS-AEB-023", "SYS", "AEB", "D", [], "The AEB system shall brake before a collision occurs.", ["VAGUE"]),
    ("SYS-LKA-022", "SYS", "LKA", "C", [], "The LKA system shall keep the vehicle in the centre of the lane.", ["VAGUE"]),
    ("SYS-ACC-023", "SYS", "ACC", "B", [], "The ACC system shall follow the preceding vehicle at a safe distance.", ["VAGUE"]),
    ("SYS-BSD-022", "SYS", "BSD", "A", [], "The BSD warning light shall be visible to the driver.", ["VAGUE"]),
    ("SYS-DIAG-021", "SYS", "DIAG", "B", [], "The ADAS ECU shall log and transmit sensor faults to the gateway.", ["COMPOUND"]),
    ("SYS-ACC-024", "SYS", "ACC", "B", [], "When the driver selects the sport mode, the ACC system shall use a time gap of 1.0 s.", []),
]
HO_CONFLICTS: list[tuple[str, str]] = []
HO_DUPLICATES: list[tuple[str, str]] = []
HO_TESTS = {
    "TC-120": ["SYS-AEB-020", "SW-AEB-120"], "TC-121": ["SYS-AEB-021"], "TC-122": ["SYS-AEB-022"], "TC-123": ["SW-AEB-121"],
    "TC-220": ["SYS-ACC-020"], "TC-221": ["SYS-ACC-021"], "TC-222": ["SYS-ACC-022"], "TC-223": ["SW-ACC-220"],
    "TC-320": ["SYS-LKA-020", "SW-LKA-320"], "TC-321": ["SYS-LKA-021"], "TC-420": ["SYS-BSD-020"], "TC-421": ["SYS-BSD-021"],
    "TC-520": ["SYS-HMI-020"], "TC-521": ["SYS-DIAG-020"], "TC-124": ["SYS-AEB-023"], "TC-322": ["SYS-LKA-022"],
    "TC-224": ["SYS-ACC-023", "SYS-ACC-024"], "TC-422": ["SYS-BSD-022"], "TC-522": ["SYS-DIAG-021"],
}
HO_ISSUES = [
    ("ISS-101", "Late braking for crossing bicycle", "Cyclist dummy crossing at 25 km/h, TTC 1.0 s: the brakes were applied with only 3 m/s².", ["SYS-AEB-020"], None, True),
    ("ISS-102", "Cyclist lost by tracker at long range", "Cyclists are dropped by the tracker beyond 40 m on the test track.", ["SW-AEB-120"], None, True),
    ("ISS-103", "ACC keeps speed after cut-in", "A car cut in 15 m ahead and the ACC did not slow down nor alert the driver.", ["SYS-ACC-020"], None, True),
    ("ISS-104", "Cut-in vehicle ignored by ACC", "Vehicle merging into our lane at short distance: no deceleration from ACC.", ["SYS-ACC-020"], "ISS-103", True),
    ("ISS-105", "Set speed error of 5 km/h", "With ACC engaged at 110 km/h, the actual speed oscillates between 105 and 115 km/h.", ["SYS-ACC-022"], None, False),
    ("ISS-106", "LKA stays active when camera is dazzled", "Low sun in front of the camera: LKA kept steering for 2 s with unreliable lane data.", ["SYS-LKA-020", "SW-LKA-320"], None, True),
    ("ISS-107", "Rear approaching car warned too late", "Fast car approaching from behind: blind spot warning only when it was already in the blind spot.", ["SYS-BSD-020"], None, False),
    ("ISS-108", "Speed limit missing on cluster", "The speed limit sign value is not displayed next to the ACC set speed.", ["SYS-HMI-020"], None, False),
    ("ISS-109", "No safe state on undervoltage", "Supply dropped to 8.5 V during cranking and the ECU did not switch to safe state.", ["SYS-DIAG-020"], None, True),
    ("ISS-110", "Undervoltage reaction missing during engine start", "When the battery voltage falls under 9 V at engine start, the ADAS ECU keeps running normally.", ["SYS-DIAG-020"], "ISS-109", True),
    ("ISS-111", "Haptic feedback felt as aggressive", "Testers describe the steering wheel vibration of LKA as too strong.", ["SYS-LKA-021"], None, False),
    ("ISS-112", "Override by driver not respected", "Driver pressed the accelerator pedal strongly but AEB kept braking for 0.8 s.", ["SYS-AEB-021"], None, True),
]


# --- Jeu de TEST verrouillé : écrit avant les améliorations de la v0.2, jamais utilisé pour régler ---
TEST_REQS = [
    ("SYS-AEB-040", "SYS", "AEB", "D", [], "When an oncoming vehicle is detected in the ego lane with a TTC below 2.0 s, the AEB system shall apply a deceleration of at least 7 m/s².", []),
    ("SYS-AEB-041", "SYS", "AEB", "D", [], "When an oncoming vehicle is detected in the ego lane with a TTC below 2.0 s, the AEB system shall apply a deceleration of at least 4 m/s².", []),
    ("SYS-AEB-042", "SYS", "AEB", "B", [], "The AEB system shall inform the driver about the reason of each intervention in an understandable manner.", ["VAGUE"]),
    ("SYS-AEB-043", "SYS", "AEB", "D", [], "While the trailer mode is active, the AEB system shall not apply emergency braking.", []),
    ("SYS-AEB-044", "SYS", "AEB", "D", [], "When an obstacle is detected below 10 m while the trailer mode is active, the AEB system shall apply emergency braking within 300 ms.", []),
    ("SW-AEB-140", "SW", "AEB", "D", ["SYS-AEB-040"], "The arbitration module shall forward the AEB deceleration request to the brake system within 40 ms.", []),
    ("SW-AEB-141", "SW", "AEB", "A", ["SYS-AEB-043"], "The trailer detection function shall set the trailer flag when a trailer is connected.", []),
    ("SYS-ACC-040", "SYS", "ACC", "B", [], "While ACC is active and the road is wet, the ACC system shall increase the time gap by 0.5 s.", []),
    ("SYS-ACC-041", "SYS", "ACC", "B", [], "The ACC system shall adapt its behaviour to the traffic situation.", ["VAGUE"]),
    ("SYS-ACC-042", "SYS", "ACC", "B", [], "The ACC system shall decelerate gently when approaching a slower vehicle.", ["VAGUE"]),
    ("SW-ACC-240", "SW", "ACC", "B", ["SYS-ACC-040"], "The rain sensor interface shall report the wiper status every 100 ms and the rain intensity every 500 ms.", ["COMPOUND"]),
    ("SYS-LKA-040", "SYS", "LKA", "C", [], "If the lane markings are lost for more than 1 s, then the LKA system shall return the steering control to the driver within 200 ms.", []),
    ("SYS-LKA-041", "SYS", "LKA", "C", [], "The LKA system ought to limit the steering rate to 10 deg/s.", ["WEAK_MODAL"]),
    ("SYS-LKA-042", "SYS", "LKA", "QM", [], "The LKA system shall warn the driver about lane departure, road edges, construction zones, and similar situations.", ["OPEN_ENDED"]),
    ("SYS-BSD-040", "SYS", "BSD", "A", [], "When the driver opens a door while a cyclist approaches from behind within 30 m, the BSD system shall activate the exit warning within 200 ms.", []),
    ("SYS-BSD-041", "SYS", "BSD", "A", [], "Their warning shall be repeated every 2 s while the hazard remains.", ["PRONOUN"]),
    ("SYS-HMI-040", "SYS", "HMI", "QM", [], "The ADAS HMI shall display the AEB status icon with a minimum height of 8 mm.", []),
    ("SYS-DIAG-040", "SYS", "DIAG", "B", [], "The ADAS ECU shall detect a camera failure within 500.", ["MISSING_UNIT"]),
    ("SYS-DIAG-041", "SYS", "DIAG", "B", [], "The ADAS ECU shall monitor all sensors permanently.", ["VAGUE"]),
]
TEST_CONFLICTS = [("SYS-AEB-040", "SYS-AEB-041"), ("SYS-AEB-043", "SYS-AEB-044")]
TEST_DUPLICATES: list[tuple[str, str]] = []
TEST_TESTS = {
    "TC-140": ["SYS-AEB-040", "SW-AEB-140"], "TC-141": ["SYS-AEB-041"], "TC-142": ["SYS-AEB-042"], "TC-143": ["SYS-AEB-043", "SW-AEB-141"],
    "TC-144": ["SYS-AEB-044"], "TC-240": ["SYS-ACC-040", "SW-ACC-240"], "TC-241": ["SYS-ACC-041"], "TC-242": ["SYS-ACC-042"],
    "TC-340": ["SYS-LKA-040"], "TC-341": ["SYS-LKA-041"], "TC-342": ["SYS-LKA-042"], "TC-440": ["SYS-BSD-040"],
    "TC-441": ["SYS-BSD-041"], "TC-540": ["SYS-DIAG-040"], "TC-541": ["SYS-DIAG-041"],
}
# Non couverte volontairement : SYS-HMI-040
TEST_ISSUES = [
    ("ISS-201", "AEB too weak against oncoming car", "Head-on scenario with a TTC of 1.8 s: the measured deceleration was only 4.5 m/s².", ["SYS-AEB-040", "SYS-AEB-041"], None, True),
    ("ISS-202", "Emergency braking while towing a trailer", "Trailer connected: AEB braked hard at 70 km/h because of a sign gantry over the road.", ["SYS-AEB-043"], None, True),
    ("ISS-203", "AEB intervened with a caravan attached", "With the caravan hitched, an emergency braking was triggered on the highway.", ["SYS-AEB-043"], "ISS-202", True),
    ("ISS-204", "Time gap not increased on wet road", "Rain detected and wipers on, but ACC kept the 1.5 s gap.", ["SYS-ACC-040"], None, False),
    ("ISS-205", "Steering not returned when lines disappear", "Lane lines faded for 2 s in a tunnel and LKA continued steering for 900 ms.", ["SYS-LKA-040"], None, True),
    ("ISS-206", "LKA keeps control in tunnel without markings", "No lane markings in the tunnel section: LKA did not give the steering back to the driver.", ["SYS-LKA-040"], "ISS-205", True),
    ("ISS-207", "Steering rate too high", "The steering wheel moved at 18 deg/s during an LKA intervention.", ["SYS-LKA-041"], None, True),
    ("ISS-208", "Exit warning missing for cyclist", "Rear door opened with a cyclist 20 m behind: no exit warning was given.", ["SYS-BSD-040"], None, False),
    ("ISS-209", "Exit warning not repeated", "The exit warning is shown once and never repeated although the cyclist is still approaching.", ["SYS-BSD-041"], None, False),
    ("ISS-210", "AEB icon too small", "The AEB status icon measures 5 mm in height on the cluster.", ["SYS-HMI-040"], None, False),
    ("ISS-211", "Camera fault detected late", "Camera unplugged: the failure was detected after 2 s.", ["SYS-DIAG-040"], None, False),
    ("ISS-212", "Brake request forwarded late by arbitration", "The AEB deceleration request reaches the brake system after 65 ms.", ["SW-AEB-140"], None, True),
    ("ISS-213", "Rain intensity not reported", "The rain sensor interface never sends the rain intensity value.", ["SW-ACC-240"], None, False),
]


def _reqs(rows):
    return [{"id": r[0], "level": r[1], "feature": r[2], "asil": r[3], "parents": r[4], "text": r[5]} for r in rows]


def _annotations(rows, conflicts, duplicates, issues):
    return {
        "requirements": {r[0]: sorted(r[6]) for r in rows},
        "conflicts": [sorted(p) for p in conflicts],
        "duplicates": [sorted(p) for p in duplicates],
        "issues": {i[0]: {"linked": i[3], "duplicate_of": i[4], "safety_relevant": i[5]} for i in issues},
    }


def _issues(rows):
    return [{"id": i[0], "title": i[1], "description": i[2]} for i in rows]


def _tests(tests):
    return [{"id": k, "verifies": v} for k, v in tests.items()]


def write(name: str, data) -> None:
    (OUT / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for split, reqs, tests, issues, conflicts, dups in (
        ("dev", DEV_REQS, DEV_TESTS, DEV_ISSUES, DEV_CONFLICTS, DEV_DUPLICATES),
        ("validation", HO_REQS, HO_TESTS, HO_ISSUES, HO_CONFLICTS, HO_DUPLICATES),
        ("test", TEST_REQS, TEST_TESTS, TEST_ISSUES, TEST_CONFLICTS, TEST_DUPLICATES),
    ):
        project = {
            "name": f"NovaDrive ADAS (fictif) – {split}",
            "requirements": _reqs(reqs),
            "tests": _tests(tests),
            "issues": _issues(issues),
        }
        write(f"novadrive_{split}.json", project)
        write(f"annotations_{split}.json", _annotations(reqs, conflicts, dups, issues))
    print(f"dev : {len(DEV_REQS)} exigences, {len(DEV_ISSUES)} anomalies ; "
          f"validation : {len(HO_REQS)} / {len(HO_ISSUES)} ; test : {len(TEST_REQS)} / {len(TEST_ISSUES)} -> {OUT}")


if __name__ == "__main__":
    main()
