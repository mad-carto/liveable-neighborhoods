# Environmental Indices Overview (H3 Resolution 7)

This document summarizes all environmental indicators computed per H3 cell, including both greenness metrics, heat exposure, air quality, pollution severity, and the missing-data handling workflow.

---

# 🌿 1. Greenness Index — Total Area (GI_total)

**What it measures:**  
Overall greenness of the cell.

**Formula:**  
GI_total = A_green / A_total

**Description:**  
Fraction of the H3 cell covered by green land-cover classes (forest, park, grassland, shrubs, agriculture, etc.).

## Nice to have / Outlook:
A function that calculates the GI based on weights describing the impact of different land cover types (i.e. forest vs urban park) on mitigating climate

**Interpretation:**  
“How much of this cell is green?”  
Globally comparable across cities.


---

# 🏙️🌿 2. Greenness Index — Built Environment (GI_built)

**What it measures:**  
Green availability relative to built-up surfaces.

**Formula:**  
GI_built = A_green / A_built

**Special handling:**  
If A_built = 0 → mark as NULL or non-built cell (park, water, forest).

**Interpretation:**  
“How green is the built environment where people live and move?”  
Useful for accessibility, livability, and environmental justice.

---

# 🌡️ 3. Heat Exposure Index (HEI)

**What it measures:**  
Relative heat stress inside the city.

**Formula:**  
1. Heat Load (HL) = (T_max + AT_max) / 2  
2. HEI = (HL - HL_min) / (HL_max - HL_min)

**Description:**  
Uses maximum temperature and maximum apparent temperature over the selected period, normalized within each city.

**Interpretation:**  
“How hot does this cell feel compared to the rest of the city?”

---

# 🌬️ 4. Air Quality Index (AQI)

**What it measures:**  
Overall air cleanliness relative to WHO guidelines.

**Formula:**  
AQI = (AQI_PM25 + AQI_NO2 + AQI_O3) / 3

Where:  
AQI_PM25 = min(1, PM25 / 25)  
AQI_NO2  = min(1, NO2 / 40)  
AQI_O3   = min(1, O3 / 100)

**Interpretation:**  
Lower = clean air; higher = unhealthy.

---

# 💨 5. Pollution Severity Index (PSI)

**What it measures:**  
Weighted health impact of air pollution.

**Formula:**  
PSI = 0.5·AQI_PM25 + 0.3·AQI_NO2 + 0.2·AQI_O3

**Interpretation:**  
“How harmful is the air people breathe in this cell?”

---

# 🌬️📉 6. Missing Air-Quality Data Handling (k = 1 only)

| Step | Source | Logic |
|------|--------|-------|
| **1** | Sensor in the cell | Use measured pollutant values |
| **2** | k=1 neighbors | Mean of neighbors that have sensor data |
| **3** | Open-Meteo Air Quality | Use modeled values for remaining missing pollutants |

Ensures full PM2.5, NO2, and O3 coverage before computing AQI and PSI.

---

# ✔ Summary Table

| Index | Measures | Description | Formula |
|-------|----------|-------------|---------|
| GI_total | Overall greenness | Vegetation fraction of the cell | A_green / A_total |
| GI_built | Urban greenery | Vegetation relative to built area | A_green / A_built |
| HEI | Heat stress | Normalized heat load | (HL - HL_min) / (HL_max - HL_min) |
| AQI | Air quality | WHO-normalized pollutants | Mean of pollutant AQIs |
| PSI | Pollution severity | Weighted health impact | 0.5·PM25 + 0.3·NO2 + 0.2·O3 |

---

# End of Document
