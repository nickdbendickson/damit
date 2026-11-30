# Address points by state (DamIT Hazard 0.6.0)

Generated from `damit_hazard/data/address_point_sources.json` (as of 2026-11-30). NAD county counts come from the live USDOT
[NAD County Participation Status](https://services.arcgis.com/xOi1kZaI0eWDREZv/arcgis/rest/services/NAD_County_Participation_Status/FeatureServer/2) layer; the NAD points layer is [Address_Points_from_National_Address_Database_view](https://services.arcgis.com/xOi1kZaI0eWDREZv/arcgis/rest/services/Address_Points_from_National_Address_Database_view/FeatureServer/0) (compiled 2026-09-30).

**Do all states use the NAD?** No. The NAD is voluntary: a state (or county) sends its address points to USDOT. On 2026-11-30, 28 states and DC are fully in it (95% or more of counties), 9 states partly, and 13 states (CA, FL, GA, ID, LA, MO, PA, SC thin; HI, MI, MS, NH, NV none) plus most territories have little or nothing in it, mostly because the state has no statewide layer or keeps its 911 data non-public.

DamIT Hazard asks, in order: your layer for the state (`address_points_by_state`), a built-in state ArcGIS layer (column *Queried*), then the NAD. State-layer links other than the NAD were found by web search and were **not reachable from the build machine**, so they are not live-checked.

Coverage: *full* >= 95% of counties in the NAD, *partial* 40-94%, *thin* 1-39%, *none* 0%.

| State | NAD coverage | Counties in NAD / total | Missing because | State's own layer | Agency | License / access | Refresh | Queried |
|---|---|---|---|---|---|---|---|---|
| AS American Samoa | none (0%) | 0 / 6 | no statewide data 6 | - | - | - | - | - |
| GU Guam | none (0%) | 0 / 1 | no statewide data 1 | - | - | - | - | - |
| HI Hawaii | none (0%) | 0 / 6 | not public 6 | [none public](https://planning.hawaii.gov/gis/) (NAD: not in public domain.) | Hawaii Statewide GIS Program | - | - | - |
| MI Michigan | none (0%) | 0 / 83 | not public 83 | [State E911 civic addresses](https://www.michigan.gov/dtmb/services/gis) (Detroit publishes its own.) | Michigan DTMB | Not public (NAD: not in public domain) | - | - |
| MP Commonwealth of the Northern Mariana Islands | none (0%) | 0 / 15 | no statewide data 15 | - | - | - | - | - |
| MS Mississippi | none (0%) | 0 / 82 | no statewide data 82 | [County point addresses](https://maris.mississippi.edu/HTML/DATA/data_Cadastral/PointAddressesCounty.html) (No statewide public layer; per-county downloads.) | MARIS | MARIS terms | per county | - |
| NH New Hampshire | none (0%) | 0 / 10 | not public 10 | [E911 address points](https://desc.dos.nh.gov/our-services/data-operations) | NH Division of Emergency Services and Communications | Not public (NAD: not in public domain) | - | - |
| NV Nevada | none (0%) | 0 / 17 | no statewide data 17 | none found (County records only.) | - | - | - | - |
| PR Puerto Rico | none (0%) | 0 / 85 | awaiting 85 | - | - | - | - | - |
| CA California | thin (14%) | 10 / 74 | no statewide data 64 | [County layers only](https://geo.sandag.org/server/rest/services/Hosted/Address_Points_NG911/FeatureServer/0) (No statewide layer. 10 of 74 counties in the NAD.) | counties (e.g. SanGIS San Diego NG911, LA County CAMS, Tulare NG911) | San Diego: ODC PDDL; others per county | per county | - |
| FL Florida | thin (10%) | 8 / 77 | no statewide data 69 | County layers only (No statewide public layer found.) | counties (e.g. Broward, Lake, Citrus) | per county | per county | - |
| GA Georgia | thin (7%) | 12 / 180 | no statewide data 168 | [GIO NG911 Data Hub](https://gio.ga.gov/) (No public statewide download found; 12 counties in the NAD.) | Georgia Geospatial Information Office | Not confirmed public | - | - |
| ID Idaho | thin (18%) | 8 / 44 | awaiting 36 | [none public](https://gis.idaho.gov/) (8 of 44 counties in the NAD; 36 awaiting.) | Idaho Geospatial Office (S4270 standard) | - | - | - |
| LA Louisiana | thin (4%) | 3 / 67 | no statewide data 64 | Parish layers only (No statewide layer.) | parishes (Ascension, Orleans, East Baton Rouge) | per parish | per parish | - |
| MO Missouri | thin (23%) | 26 / 115 | no statewide data 89 | [MoNAD (feeds the NAD)](https://www.msdis.missouri.edu/) (26 of 115 counties in the NAD.) | Missouri GIS Advisory Council / MSDIS | via the NAD | - | - |
| PA Pennsylvania | thin (15%) | 10 / 68 | awaiting 58 | [County address points on PASDA](https://www.pasda.psu.edu/) (PEMA NG911 statewide set is not public.) | PASDA (county 911 offices) | Per county (public on PASDA) | per county (Allegheny monthly) | - |
| SC South Carolina | thin (4%) | 2 / 48 | not public 46 | [Statewide address points](https://rfa.sc.gov/mapping) | SC RFA GIS | Not public (NAD: not in public domain) | - | - |
| AK Alaska | partial (62%) | 28 / 45 | awaiting 17 | - | - | - | - | - |
| CO Colorado | partial (76%) | 61 / 80 | no statewide data 11, not public 6, awaiting 2 | [Colorado statewide address points (annual data call)](https://geodata.colorado.gov/) (Already in the NAD for 61 counties.) | Colorado OIT GIS | Public for counties that share as Public | annual | - |
| KS Kansas | partial (77%) | 81 / 105 | not public 24 | [Kansas NG911 address points](https://www.kansas911.org/) | Kansas 911 Coordinating Council / DASC | Not public (NAD: 24 counties 'not in public domain') | - | - |
| MN Minnesota | partial (61%) | 53 / 87 | not public 34 | [Address Points, Compiled from Opt-In Open Counties](https://gisdata.mn.gov/dataset/loc-addresses-open) (Download (GeoPackage / FGDB); opt-in counties only. Set it with address_points_by_state.) | MnGeo | No license stated; see the Commons disclaimer | quarterly | - |
| NE Nebraska | partial (92%) | 86 / 93 | awaiting 7 | [Nebraska Address Points (NG911)](https://giscat.ne.gov/enterprise/rest/services/Address_Points/FeatureServer/0) (Used only where the county is not in the NAD (7 counties awaiting). Layer id 0 not checked from the build machine.) | Nebraska Public Service Commission / OCIO | Public; acknowledgement of the Nebraska PSC appreciated | as local 911 authorities submit | yes |
| OK Oklahoma | partial (82%) | 63 / 77 | awaiting 14 | [NG911 statewide address points](https://okmaps.org/OGI/search.aspx) (Also sent to the NAD; address standard v3 mandatory Jan 2027.) | Oklahoma 911 Management Authority / OKMAPS | Public download | as PSAPs upload | - |
| SD South Dakota | partial (68%) | 586 / 856 | not public 270 | [SD 911 GIS (DIMES)](https://dps.sd.gov/) (Sioux Falls publishes its own (CC BY).) | SD Department of Public Safety 911 | Portal login; not confirmed public | continuous | - |
| VI United States Virgin Islands | partial (40%) | 2 / 5 | awaiting 3 | - | - | - | - | - |
| WI Wisconsin | partial (85%) | 61 / 72 | no statewide data 11 | [Statewide address integration 2018 (V4 call for data)](https://web.s3.wisc.edu/rml-gisdata/WI_Addresses_2018.zip) (58 counties, 2018. Stale: prefer a county layer.) | WI DOA Land Information Program / State Cartographer's Office | Public | none (2018 snapshot) | - |
| WY Wyoming | partial (52%) | 12 / 23 | no statewide data 11 | [NG911 GIS Data Migration Portal](https://www.dot.state.wy.us/home/administration/public-safety-communications-commission/next-generation-911/resources-and-documents.html) (12 of 23 counties in the NAD (county partners).) | WYDOT Public Safety Communications Commission | Not confirmed public | - | - |
| AL Alabama | full (100%) | 68 / 68 | - | - | - | - | - | - |
| AR Arkansas | full (100%) | 75 / 75 | - | - | - | - | - | - |
| AZ Arizona | full (100%) | 15 / 15 | - | - | - | - | - | - |
| CT Connecticut | full (100%) | 9 / 9 | - | - | - | - | - | - |
| DC District of Columbia | full (100%) | 1 / 1 | - | - | - | - | - | - |
| DE Delaware | full (100%) | 3 / 3 | - | - | - | - | - | - |
| IA Iowa | full (100%) | 99 / 99 | - | - | - | - | - | - |
| IL Illinois | full (98%) | 100 / 102 | not public 2 | - | - | - | - | - |
| IN Indiana | full (100%) | 92 / 92 | - | - | - | - | - | - |
| KY Kentucky | full (100%) | 121 / 121 | - | - | - | - | - | - |
| MA Massachusetts | full (100%) | 14 / 14 | - | - | - | - | - | - |
| MD Maryland | full (96%) | 23 / 24 | not public 1 | - | - | - | - | - |
| ME Maine | full (100%) | 16 / 16 | - | - | - | - | - | - |
| MT Montana | full (100%) | 56 / 56 | - | - | - | - | - | - |
| NC North Carolina | full (100%) | 100 / 100 | - | - | - | - | - | - |
| ND North Dakota | full (100%) | 53 / 53 | - | [NG911 Site/Structure Address Points (NDGISHUB_address_points)](https://gishubdata-ndgov.hub.arcgis.com/) (Read from the DamIT offline pack first (e911_pack.py); the NAD copy of ND is older (DateUpdate 2022 at Casselton).) | ND GIS Hub / ND 911 | Public, provided as is | continuous (county 911 edits) | - |
| NJ New Jersey | full (100%) | 21 / 21 | - | - | - | - | - | - |
| NM New Mexico | full (100%) | 34 / 34 | - | - | - | - | - | - |
| NY New York | full (100%) | 62 / 62 | - | - | - | - | - | - |
| OH Ohio | full (100%) | 88 / 88 | - | - | - | - | - | - |
| OR Oregon | full (100%) | 36 / 36 | - | - | - | - | - | - |
| RI Rhode Island | full (100%) | 5 / 5 | - | - | - | - | - | - |
| TN Tennessee | full (100%) | 102 / 102 | - | - | - | - | - | - |
| TX Texas | full (100%) | 254 / 254 | - | - | - | - | - | - |
| UT Utah | full (100%) | 29 / 29 | - | - | - | - | - | - |
| VA Virginia | full (100%) | 138 / 138 | - | - | - | - | - | - |
| VT Vermont | full (100%) | 15 / 15 | - | - | - | - | - | - |
| WA Washington | full (100%) | 38 / 38 | - | - | - | - | - | - |
| WV West Virginia | full (100%) | 55 / 55 | - | - | - | - | - | - |

Notes: South Dakota and a few other states are split finer than counties in the status layer, so their totals are rows, not counties. Overture Maps' US addresses come from the NAD, so they add nothing for the gap states. For a gap state, the practical source is the county 911 / GIS office's own address-point layer: give it as `ADDRESS_POINTS`, or set it once per state in `address_points_by_state`.
