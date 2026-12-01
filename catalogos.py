"""Catálogos de apoyo para los formularios: marcas de refacciones y vehículos frecuentes en México.

Son listas de ayuda para capturar más rápido (listas desplegables); no son una fuente oficial ni exhaustiva.
Siempre se puede elegir «Otra marca…» o escribir la compatibilidad a mano.
"""

MARCAS_REFACCIONES = [
    "AC Delco", "Bendix", "Bosch", "Brembo", "Bridgestone", "Castrol", "Champion", "Continental", "Dayco",
    "Denso", "Exide", "Ferodo", "Fram", "Fritec", "Gates", "Gonher", "Goodyear", "Hella", "Interfil", "LTH",
    "Mann-Filter", "Michelin", "Mobil", "Monroe", "Moog", "Motorcraft", "Mopar", "NGK", "Philips", "Pennzoil",
    "Pirelli", "Prestone", "Sachs", "Shell Helix", "SKF", "TRW", "Valeo", "Valvoline", "Varta", "Wagner",
    "Genérica / sin marca",
]

# marca -> modelos frecuentes en el parque vehicular mexicano
VEHICULOS = {
    "Nissan": ["Tsuru", "March", "Versa", "Sentra", "Tiida", "Kicks", "NP300", "Frontier", "X-Trail", "Altima", "Note"],
    "Chevrolet": ["Chevy", "Aveo", "Spark", "Beat", "Sonic", "Onix", "Cavalier", "Silverado", "Equinox", "Tracker", "S10"],
    "Volkswagen": ["Sedán (Vocho)", "Jetta", "Vento", "Polo", "Gol", "Golf", "Pointer", "Tiguan", "Saveiro", "Virtus", "Taos"],
    "Ford": ["Fiesta", "Focus", "Figo", "Ikon", "Ranger", "F-150", "Escape", "Explorer", "Mustang", "EcoSport", "Lobo"],
    "Toyota": ["Corolla", "Yaris", "Hilux", "Camry", "RAV4", "Avanza", "Tacoma", "Tundra", "Prius"],
    "Honda": ["Civic", "City", "Accord", "CR-V", "HR-V", "Fit", "Odyssey", "Pilot"],
    "Mazda": ["Mazda 2", "Mazda 3", "Mazda 6", "CX-3", "CX-5", "CX-30"],
    "Hyundai": ["Grand i10", "i10", "Accent", "Elantra", "Tucson", "Creta", "Santa Fe"],
    "Kia": ["Rio", "Forte", "Sportage", "Soul", "Seltos", "Picanto"],
    "Dodge": ["Attitude", "Neon", "Journey", "Ram 1500", "Charger", "Durango"],
    "Chrysler": ["Jeep Wrangler", "Jeep Cherokee", "PT Cruiser", "Town & Country"],
    "SEAT": ["Ibiza", "León", "Córdoba", "Toledo", "Ateca"],
    "Renault": ["Clio", "Duster", "Logan", "Sandero", "Kwid", "Kangoo"],
    "Suzuki": ["Swift", "Ignis", "Vitara", "Ertiga", "Jimny"],
    "Mitsubishi": ["Lancer", "L200", "Outlander", "Mirage"],
    "Peugeot": ["206", "207", "307", "Partner"],
    "BMW": ["Serie 1", "Serie 3", "X1"],
    "Mercedes-Benz": ["Clase A", "Clase C"],
    "Audi": ["A3", "A4"],
    "Pontiac": ["G3", "Matiz"],
}
