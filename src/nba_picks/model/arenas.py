"""Where each team plays, for travel distance. Keys are ESPN team ids."""

import numpy as np

from nba_picks.model.history import Floats

# latitude, longitude, hours behind Eastern time, high altitude
ARENAS: dict[int, tuple[float, float, int, bool]] = {
    1: (33.76, -84.40, 0, False),  # Atlanta
    2: (42.37, -71.06, 0, False),  # Boston
    3: (29.95, -90.08, 1, False),  # New Orleans
    4: (41.88, -87.67, 1, False),  # Chicago
    5: (41.50, -81.69, 0, False),  # Cleveland
    6: (32.79, -96.81, 1, False),  # Dallas
    7: (39.75, -105.01, 2, True),  # Denver
    8: (42.34, -83.06, 0, False),  # Detroit
    9: (37.77, -122.39, 3, False),  # Golden State
    10: (29.75, -95.36, 1, False),  # Houston
    11: (39.76, -86.16, 0, False),  # Indiana
    12: (33.94, -118.34, 3, False),  # LA Clippers
    13: (34.04, -118.27, 3, False),  # LA Lakers
    14: (25.78, -80.19, 0, False),  # Miami
    15: (43.05, -87.92, 1, False),  # Milwaukee
    16: (44.98, -93.28, 1, False),  # Minnesota
    17: (40.68, -73.97, 0, False),  # Brooklyn
    18: (40.75, -73.99, 0, False),  # New York
    19: (28.54, -81.38, 0, False),  # Orlando
    20: (39.90, -75.17, 0, False),  # Philadelphia
    21: (33.45, -112.07, 2, False),  # Phoenix
    22: (45.53, -122.67, 3, False),  # Portland
    23: (38.58, -121.50, 3, False),  # Sacramento
    24: (29.43, -98.44, 1, False),  # San Antonio
    25: (35.46, -97.52, 1, False),  # Oklahoma City
    26: (40.77, -111.90, 2, True),  # Utah
    27: (38.90, -77.02, 0, False),  # Washington
    28: (43.64, -79.38, 0, False),  # Toronto
    29: (35.14, -90.05, 1, False),  # Memphis
    30: (35.23, -80.84, 0, False),  # Charlotte
}
TABLE = np.array([(0.0, 0.0, 0.0, 0.0), *[ARENAS[team] for team in range(1, 31)]], dtype=float)


def distance_km(origin: Floats, destination: Floats) -> Floats:
    """Great-circle distance between rows of TABLE."""
    lat1, lon1 = np.radians(origin[:, 0]), np.radians(origin[:, 1])
    lat2, lon2 = np.radians(destination[:, 0]), np.radians(destination[:, 1])
    half = (
        np.sin((lat2 - lat1) / 2) ** 2
        + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    )
    result: Floats = 12742 * np.arcsin(np.sqrt(half))
    return result
