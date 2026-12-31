"""Known locations used to QUALIFY a boundary file (not shipped data about fires).
(name, lat, lon, expected province among the 38 current names). 'coast' marks points that sit on the shoreline,
where simplified polygons may legitimately miss."""
CONTROL_POINTS = [
    ("Palangka Raya", -2.21, 113.92, "Kalimantan Tengah", False), ("Pekanbaru", 0.51, 101.45, "Riau", False), ("Jambi", -1.61, 103.61, "Jambi", False),
    ("Palembang", -2.99, 104.76, "Sumatera Selatan", False), ("Pontianak", -0.03, 109.33, "Kalimantan Barat", False),
    ("Banjarmasin", -3.32, 114.59, "Kalimantan Selatan", False), ("Samarinda", -0.50, 117.15, "Kalimantan Timur", False),
    ("Tanjung Selor", 2.84, 117.37, "Kalimantan Utara", False), ("Merauke", -8.50, 140.40, "Papua Selatan", False),
    ("Jayapura", -2.53, 140.72, "Papua", True), ("Timika", -4.53, 136.89, "Papua Tengah", False), ("Wamena", -4.10, 138.95, "Papua Pegunungan", False),
    ("Sorong", -0.88, 131.26, "Papua Barat Daya", False), ("Manokwari", -0.86, 134.06, "Papua Barat", False), ("Ambon", -3.70, 128.18, "Maluku", True),
    ("Ternate", 0.79, 127.38, "Maluku Utara", False), ("Makassar", -5.15, 119.43, "Sulawesi Selatan", False), ("Palu", -0.90, 119.87, "Sulawesi Tengah", False),
    ("Kendari", -3.97, 122.51, "Sulawesi Tenggara", False), ("Manado", 1.47, 124.84, "Sulawesi Utara", False), ("Mamuju", -2.68, 118.89, "Sulawesi Barat", False),
    ("Gorontalo", 0.54, 123.06, "Gorontalo", False), ("Kupang", -10.17, 123.61, "Nusa Tenggara Timur", False), ("Mataram", -8.58, 116.12, "Nusa Tenggara Barat", False),
    ("Denpasar", -8.65, 115.22, "Bali", False), ("Banda Aceh", 5.55, 95.32, "Aceh", False), ("Medan", 3.59, 98.67, "Sumatera Utara", False),
    ("Padang", -0.95, 100.35, "Sumatera Barat", False), ("Bengkulu", -3.80, 102.26, "Bengkulu", True), ("Bandar Lampung", -5.43, 105.26, "Lampung", False),
    ("Pangkalpinang", -2.13, 106.11, "Kepulauan Bangka Belitung", False), ("Tanjung Pinang", 0.92, 104.45, "Kepulauan Riau", False), ("Serang", -6.12, 106.15, "Banten", False),
    ("Jakarta", -6.21, 106.85, "DKI Jakarta", False), ("Bandung", -6.92, 107.61, "Jawa Barat", False), ("Semarang", -6.97, 110.42, "Jawa Tengah", False),
    ("Yogyakarta", -7.80, 110.37, "Daerah Istimewa Yogyakarta", False), ("Surabaya", -7.25, 112.75, "Jawa Timur", False),
    ("Dumai", 1.67, 101.45, "Riau", False), ("Cilacap", -7.73, 109.01, "Jawa Tengah", False), ("Sampit", -2.54, 112.95, "Kalimantan Tengah", False),
]
OPEN_SEA = [("Java Sea", -5.0, 110.0), ("Banda Sea", -6.0, 128.0), ("Indian Ocean", -12.0, 105.0), ("Malacca Strait", 3.0, 100.5), ("Pacific", 3.0, 135.0)]

def _norm(name: str) -> str:
    return " ".join(name.casefold().split())


# The 38 current provinces, as named by the control points (every province has at least one control point).
EXPECTED_PROVINCES = frozenset(p[3] for p in CONTROL_POINTS)
norm = _norm
