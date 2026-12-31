# Province code mapping (P3.2a)

Module: `backend/geo/province_codes.py` (standard library only). Written 2026-11-02. **No code in this table is verified against the primary decree.** Every code is **SECONDARY**.

## 1. What it does
`resolve_name(name)` maps a province name to a two-digit Kemendagri code. `normalize_name(name)` is deterministic (NFKD without combining marks, casefold, every run of non-alphanumeric characters becomes one space, a leading `provinsi` / `propinsi` / `prov` is dropped). Resolution order: ambiguous names, official names, aliases / former names. There is **no fuzzy matching**.

| Status | Meaning | `code` set? |
|---|---|---|
| `EXACT_OFFICIAL` | the normalised name equals the official spelling in the table | yes |
| `ALIAS` | a documented variant, abbreviation or alternative spelling of exactly one province | yes |
| `HISTORICAL` | a former name that points to exactly one current province (with a note) | yes |
| `AMBIGUOUS` | the name stands for several provinces (island or region names, former names of the whole Papua area); all candidates are listed | **no** |
| `UNKNOWN` | not in the table | no |
| `INVALID_INPUT` | empty, not a string, or without alphanumeric characters | no |

`code_for(name)` returns the code only when exactly one province matches. The code of an old boundary file (`KODE_PROV`) is **never used**: `check_legacy_code(name, file_code)` only *reports* a disagreement (in the legacy file, four Papua provinces share 91 and two share 92; the mapping gives 93, 94, 95, 96).

## 2. The table (SECONDARY)
| Code | Official name (as the secondary mirror of the 2025 edition spells it) | Island group | Verification | Edition | Reference date |
|---|---|---|---|---|---|
| 11 | Aceh | Sumatera | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 12 | Sumatera Utara | Sumatera | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 13 | Sumatera Barat | Sumatera | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 14 | Riau | Sumatera | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 15 | Jambi | Sumatera | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 16 | Sumatera Selatan | Sumatera | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 17 | Bengkulu | Sumatera | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 18 | Lampung | Sumatera | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 19 | Kepulauan Bangka Belitung | Sumatera | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 21 | Kepulauan Riau | Sumatera | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 31 | DKI Jakarta | Jawa | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 32 | Jawa Barat | Jawa | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 33 | Jawa Tengah | Jawa | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 34 | DI Yogyakarta | Jawa | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 35 | Jawa Timur | Jawa | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 36 | Banten | Jawa | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 51 | Bali | Bali dan Nusa Tenggara | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 52 | Nusa Tenggara Barat | Bali dan Nusa Tenggara | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 53 | Nusa Tenggara Timur | Bali dan Nusa Tenggara | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 61 | Kalimantan Barat | Kalimantan | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 62 | Kalimantan Tengah | Kalimantan | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 63 | Kalimantan Selatan | Kalimantan | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 64 | Kalimantan Timur | Kalimantan | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 65 | Kalimantan Utara | Kalimantan | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 71 | Sulawesi Utara | Sulawesi | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 72 | Sulawesi Tengah | Sulawesi | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 73 | Sulawesi Selatan | Sulawesi | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 74 | Sulawesi Tenggara | Sulawesi | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 75 | Gorontalo | Sulawesi | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 76 | Sulawesi Barat | Sulawesi | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 81 | Maluku | Maluku | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 82 | Maluku Utara | Maluku | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 91 | Papua | Papua | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 92 | Papua Barat | Papua | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 93 | Papua Selatan | Papua | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 94 | Papua Tengah | Papua | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 95 | Papua Pegunungan | Papua | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |
| 96 | Papua Barat Daya | Papua | SECONDARY | 300.2.2-2138/2025 as amended by 300.2.2-2430/2025 | 2025-06-23 |

## 3. Sources, editions, status
* **Edition in force (reported by third parties):** Kepmendagri 300.2.2-2138/2025, amended by 300.2.2-2430/2025. The date 2025-06-23 is the effective / publication date of the **amending** decree 2430/2025 as stated by a third-party regulation database (SECONDARY). The date of 2138/2025 itself is **UNKNOWN** here.
* **Superseded edition:** Kepmendagri 100.1.1-6117/2022, reported (third party) as revoked by 2138/2025.
* **Mirrors:** `github.com/cahyadsn/wilayah` (tables of the decrees). In P3.1 the 38 codes were compared with these mirrors; in P3.2a the mirror was **not re-read**, and **no file was copied from it**: the table above was typed into this repository.
* **Primary documents: not read.** Therefore the verification status of every code is `SECONDARY`, none is `PRIMARY_VERIFIED`, and the mapping must not be described as officially verified.
* **Licence / reuse status of the mapping:** the table is a list of administrative identifiers typed here; the legal status of reusing the official codes and spellings has not been assessed: **UNKNOWN**.

## 4. What still has to be verified against the primary text (checklist)
1. Obtain the primary text of Kepmendagri 300.2.2-2138/2025 and of 300.2.2-2430/2025 (Kemendagri / JDIH) and compare, for each of the 38 provinces, the two-digit code and the official spelling of the name.
2. Confirm whether 300.2.2-2430/2025 changed any PROVINCE-level code or name (it is reported to amend the annex tables, island recapitulation and the Aceh/Sumatera Utara island data; its effect on province codes is UNKNOWN here).
3. Confirm the official spelling for Yogyakarta ('DI Yogyakarta' vs 'Daerah Istimewa Yogyakarta') and Jakarta ('DKI Jakarta' vs the 'Daerah Khusus Jakarta' naming of UU 2/2024 and whether it is in force).
4. Confirm codes 93 / 94 / 95 / 96 (Papua Selatan / Papua Tengah / Papua Pegunungan / Papua Barat Daya) in the primary text; 96 was cross-checked in P3.1 against a SECONDARY list only.
5. Record the date of 300.2.2-2138/2025 itself (UNKNOWN here).

## 5. Names that are ambiguous (never forced to one province)
| Normalised name | Candidate codes | Why |
|---|---|---|
| `irian barat` | 91, 92, 93, 94, 95, 96 | former name of the whole western half of New Guinea: every current Papua province |
| `irian jaya` | 91, 92, 93, 94, 95, 96 | former name of the whole western half of New Guinea: every current Papua province |
| `java` | 31, 32, 33, 34, 35, 36 | island name: six provinces |
| `jawa` | 31, 32, 33, 34, 35, 36 | island name: six provinces |
| `kalimantan` | 61, 62, 63, 64, 65 | island name: five provinces |
| `kepulauan` | 19, 21 | prefix shared by Kepulauan Bangka Belitung and Kepulauan Riau |
| `nusa tenggara` | 52, 53 | region name: Nusa Tenggara Barat or Nusa Tenggara Timur |
| `pulau papua` | 91, 92, 93, 94, 95, 96 | island name: every current Papua province |
| `sulawesi` | 71, 72, 73, 74, 75, 76 | island name: six provinces |
| `sumatera` | 11, 12, 13, 14, 15, 16, 17, 18, 19, 21 | island name: ten provinces |
| `sumatra` | 11, 12, 13, 14, 15, 16, 17, 18, 19, 21 | island name: ten provinces |
| `tanah papua` | 91, 92, 93, 94, 95, 96 | region name: every current Papua province |

## 6. Former names and abbreviations that point to one province (status `HISTORICAL`)
| Normalised name | Code | Note |
|---|---|---|
| `aceh darussalam` | 11 | former name of Aceh (date of the rename NOT VERIFIED) |
| `daerah istimewa aceh` | 11 | former name of Aceh (date of the rename NOT VERIFIED) |
| `daerah khusus jakarta` | 31 | name used by UU 2/2024; whether it replaces 'DKI Jakarta' in the Kepmendagri tables is NOT VERIFIED |
| `dkj` | 31 | abbreviation of 'Daerah Khusus Jakarta' (see above); NOT VERIFIED |
| `irian jaya barat` | 92 | former name of Papua Barat (date of the rename NOT VERIFIED) |
| `nad` | 11 | former abbreviation of Nanggroe Aceh Darussalam |
| `nanggroe aceh darussalam` | 11 | former name of Aceh (date of the rename NOT VERIFIED) |

Other aliases (abbreviations such as `ntb`, spellings such as `sumatra utara`, `daerah istimewa yogyakarta`, `bangka belitung`, `jakarta raya`) return status `ALIAS`. Collisions are impossible by construction: the module asserts at import time that no alias maps to two provinces, that no alias shadows another province's official name, and that no ambiguous name is also an alias.

## 7. Known limits
* Yogyakarta: the secondary mirror spells it `DI Yogyakarta`; the project's boundary file says `Daerah Istimewa Yogyakarta`. Both resolve to 34; which is the official spelling is on the verification checklist.
* Jakarta: the name `Daerah Khusus Jakarta` (UU 2/2024) and its abbreviation are accepted as aliases to 31 with status `HISTORICAL` and the note **NOT VERIFIED**; whether it replaces `DKI Jakarta` in the decree tables is UNKNOWN.
* `Papua Barat` as a name existed before 2022 with a larger territory (it included what is now Papua Barat Daya, 96). A name alone cannot say which edition the writer meant: the mapping resolves it to the **current** province 92. Stored observations are not affected (no boundary-name join is made in P3.2a).
* The mapping says nothing about boundary geometry.

## 8. Tests
`tests/test_geo_province_codes.py` covers all 38 provinces (pinned codes and spellings), the cross-check with the 38 names the application already uses, aliases, former names, ambiguous names, unknown / invalid input, absence of fuzzy matching, collision detection (a mutant table fails at import), the legacy-code report, and the absence of any `PRIMARY_VERIFIED` entry.
